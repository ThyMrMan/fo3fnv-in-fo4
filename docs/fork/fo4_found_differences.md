# Differences found by runs

**Archive since 2026-12-13. The work left is in
[GitHub issues](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues), linked from each row.** Don't add
rows or change a status here: update the issue
([how work is tracked](issue_tracking.md)). This page keeps what was measured,
ruled out and read in the games' code up to that day.

The differences between the original games (TTW for Fallout 3, FNV)
and our Fallout 4 build, found by repeated automated runs and compared with
`source_diff` ([fights](fo4_source_recording_plan.md#fights), order, places).

- [Index](#index)
- [How to read a row](#reading)
- [The rows](#rows)
- [Settings where Fallout 4's value runs](#settings)

## <a id="index"></a>Index

| Row | What | Area | Now |
|---|---|---|---|
| [D1](#d1) | Officer Kendall against the radroaches | combat | [#6](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/6) |
| [D2](#d2) | Crime: minor crimes and a victim whose allies are far away | crime | [#7](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/7) |
| [D3](#d3) | A warned creature never attacks | ai | [#8](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/8) |
| [D4](#d4) | Karma for stealing | crime | [#9](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/9) |
| [D5](#d5) | How long anger over a crime lasts | crime | Finished: passes in game |
| [D6](#d6) | Companion kills: XP when a companion lands the last blow | ai | [#10](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/10) |
| [D7](#d7) | NPC gunfire: how often NPCs shoot | combat | [#11](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/11) |
| [D8](#d8) | NPC gunfire: accuracy by weapon skill | combat | [#12](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/12) |
| [D9](#d9) | NPC gunfire: one-second bursts from automatics | combat | [#13](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/13) |
| [D10](#d10) | Own-rig creatures lose limbs and explode | combat | [#14](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/14) |
| [D11](#d11) | Gore chances on people | combat | [#15](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/15) |
| [D12](#d12) | Player limb damage is halved, as in the source | combat | [#16](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/16) |
| [D13](#d13) | Crippled legs slow the player | combat | [#17](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/17) |
| [D14](#d14) | V.A.T.S.: the hidden critical meter stays empty | combat | [#18](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/18) |
| [D15](#d15) | Action points | combat | Finished: passes in game |
| [D16](#d16) | V.A.T.S.: 95 % cap, and half chance against a cloaked target | combat | [#19](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/19) |
| [D17](#d17) | Settings where Fallout 4's value still runs | combat | [#20](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/20) |
| [D18](#d18) | Leveling, the level cap and XP | player | Finished: passes in game |
| [D19](#d19) | Sleep, waiting and travel | world | [#21](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/21) |
| [D20](#d20) | Prices, discounts and currency | items | [#22](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/22) |
| [D21](#d21) | Pickpocketing, hacking and lockpicking by skill | items | [#23](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/23) |
| [D22](#d22) | Explosions fall off from the center | combat | [#24](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/24) |
| [D23](#d23) | Radiation sickness and addiction | player | [#25](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/25) |
| [D24](#d24) | Local radio stations stay local | world | [#26](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/26) |
| [D25](#d25) | Crash in the menu text code after a talk closes | engine | [#27](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/27) |
| [D26](#d26) | Broken Steel's stale MQ09 scripts | quests | Finished: fixed |
| [D27](#d27) | Recurring script errors | quests | [#28](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/28) |
| [D28](#d28) | Walking speed, falls and melee damage | player | [#29](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/29) |
| [D29](#d29) | Ammo and perk damage apply after DT | combat | [#30](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/30) |
| [D30](#d30) | Karma and reputation messages | crime | [#31](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/31) |
| [D31](#d31) | Speech challenges and dialogue tags | dialogue | [#32](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/32) |
| [D32](#d32) | Death items, and which guns use up NPC ammo | items | [#33](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/33) |
| [D33](#d33) | Leveled spawns: level modifiers and encounter zones | world | [#34](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/34) |
| [D34](#d34) | A sniffer who sees through a disguise raises the alarm | crime | [#35](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/35) |
| [D35](#d35) | Water gives too few rads | world | [#36](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/36) |
| [D36](#d36) | Healing by skill, and Hardcore sleep | player | [#37](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/37) |
| [D37](#d37) | Fleeing and allies joining | ai | [#38](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/38) |
| [D38](#d38) | Repair cap and crafted-item counts | items | [#39](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/39) |
| [D39](#d39) | Perk entry points | player | [#40](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/40) |
| [D40](#d40) | Guns keep full damage at range | combat | [#41](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/41) |
| [D41](#d41) | Map markers, quest targets and the compass | world | [#42](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/42) |
| [D42](#d42) | Radio stations fade at the edge of their range | world | [#43](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/43) |
| [D43](#d43) | Skill books | player | [#44](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/44) |
| [D44](#d44) | Scheduled people reach places in add-ons' cells | ai | [#45](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/45) |
| [D45](#d45) | Rounds per shot and weapon mods | items | [#46](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/46) |
| [D46](#d46) | Health of leveled creatures and people | combat | [#47](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/47) |
| [D47](#d47) | Scripts pause during conversations | quests | [#48](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/48) |
| [D48](#d48) | Quests fail, hand over and restart | quests | [#49](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/49) |
| [D49](#d49) | Creatures open doors and swim | ai | [#50](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/50) |
| [D50](#d50) | Off Limits cells and doors a quest keeps locked | crime | [#51](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/51) |
| [D51](#d51) | Companions: Aggressive setting, stimpaks and the wheel | ai | [#52](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/52) |
| [D52](#d52) | Vendors: what they buy, restock | items | [#53](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/53) |
| [D53](#d53) | Stagger, knockdown and pushes | combat | [#54](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/54) |
| [D54](#d54) | Stealth Boys and cloaks hide the player | ai | [#55](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/55) |
| [D55](#d55) | Sneaking past someone avoids their greeting | dialogue | [#56](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/56) |
| [D56](#d56) | People between packages stay put, and finish their walks | ai | [#57](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/57) |
| [D57](#d57) | Sneak skill decides how well the player hides | ai | [#58](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/58) |
| [D58](#d58) | Hardcore: the remaining differences | player | [#59](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/59) |
| [D59](#d59) | Challenges | quests | [#60](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/60) |
| [D60](#d60) | Music in dungeons and fights | world | [#61](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/61) |
| [D61](#d61) | Weather: rain, night sky and weather sounds | world | [#62](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/62) |
| [D62](#d62) | The Moon, not a red planet, in the night sky | world | [#63](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/63) |
| [D63](#d63) | V.A.T.S.: how slow time runs while choosing targets | combat | [#64](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/64) |
| [D64](#d64) | Crash from an activation loop in DLC03EnclaveBase | engine | [#65](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/65) |
| [D65](#d65) | Freeze at a load in Point Lookout | engine | [#66](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/66) |
| [D66](#d66) | Klaxon lights turn on | quests | [#67](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/67) |
| [D67](#d67) | The Pitt's riot slaves | quests | [#68](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/68) |
| [D68](#d68) | The Zeta samurai sits to meditate | quests | [#69](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/69) |
| [D69](#d69) | Fallout 3's own karma rules | crime | Finished: no difference; the lock karma is in D21 |
| [D70](#d70) | How quickly people notice the player | ai | [#70](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/70) |
| [D71](#d71) | People talk too much in fights and in towns | dialogue | [#71](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/71) |
| [D72](#d72) | Companions: hidden while the player sneaks, stronger with Charisma | ai | [#72](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/72) |
| [D73](#d73) | Disarming a mine gives no XP | combat | [#73](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/73) |
| [D74](#d74) | Small V.A.T.S. and aim differences | combat | Finished: no difference |
| [D75](#d75) | Limb healing and bleedout | player | [#74](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/74) |
| [D76](#d76) | Leveled locks and lock XP | items | Finished: no difference |
| [D77](#d77) | Message boxes in scripts an add-on overrides | quests | Finished: passes in game |
| [D78](#d78) | Some talks open with no choices | dialogue | [#75](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/75) |
| [D79](#d79) | Dad stuck in CG01's playpen | ai | Finished: passes in game |
| [D80](#d80) | Dad's missing speech in CG03 | quests | Finished: passes in game |
| [D81](#d81) | E presses that find nobody | testing | [#76](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/76) |
| [D82](#d82) | Walks get stuck in Vault 101 | world | [#77](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/77) |
| [D83](#d83) | Crash at a teleport (graphics buffers) | engine | [#66](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/66) |
| [D84](#d84) | Shots that miss in the tests | testing | Finished: fixed in the test tools |
| [D85](#d85) | Freeze in Lanius's tent | engine | [#66](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/66) |
| [D86](#d86) | Jericho skips his line after a lost challenge | dialogue | [#78](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/78) |
| [D87](#d87) | Fights between others no longer pull in the victim's friends | crime | [#79](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/79) |
| [D88](#d88) | People who should be alive are not corpses | ai | [#80](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/80) |
| [D89](#d89) | Crash when one of our menus opens | engine | [#81](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/81) |
| [D90](#d90) | Crash at a load, in the perk list | engine | [#82](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/82) |
| [D91](#d91) | Fallout 3's distress-signal radios switch off | quests | [#83](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/83) |
| [D92](#d92) | The Laser Detonator sets off warheads | quests | [#84](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/84) |
| [D93](#d93) | A sleeper cannot be picked, only their bed | ai | [#85](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/85) |
| [D94](#d94) | Add-ons run each other's dialogue scripts | quests | [#86](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/86) |
| [D95](#d95) | Quests without scripts in some new Fallout 3 games | engine | [#87](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/87) |

## <a id="reading"></a>How to read a row

A difference seen only where a [world event](fo4_test_layers_plan.md#world-events)
was near (a fight at the talk, a notice box) is `suspect` until a second run
or the TTW run of the same span shows it again.

A `lead` comes from the disassembly session rather than a run: a mechanism
that says something should differ, waiting for a run to show it in game.

The words a status uses:

- `lead` (from disassembly, not yet run)
- `suspect` (seen once, near a world event)
- `open` (found, cause unknown)
- `mechanism known` (a reference page explains it)
- `fix sized`
- `fixed in code, not built` (the change and its doc are in; no build or run
  has shown it yet; a partly fixed row names what is still open)
- `fixed and built` (found in the built plugin or compiled scripts; untested in
  game unless the row names a passing case)
- `fixed` (with the run that confirmed it)

**Build checked 2026-12-08:** both plugins at commit `ea7a5331`, stamped
`finished`. FO3 was built 2026-12-06 from `D:\F3NV Work\export\Fallout3.esm`,
not the repo's `export/`. FNV was built 2026-12-07 with `--world WastelandNV
reached`, so the counts on FNV rows cover only that scope. The script fixes
were checked through each mod's `compile_state.json`: every `.pex` was compiled
from a `.psc` that is byte for byte today's.

## <a id="rows"></a>The rows

### <a id="d1"></a>D1: Officer Kendall against the radroaches

**Issue:** [#6](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/6)

**Case:** `fo3_opening/05_cg04` `cg04_hall`

**What differs:** Officer Kendall vs three radroaches. TTW (3 runs): fight 7–13
s, he takes 4–12 bites, kills 2–3, never loses. Ours (3 runs, reach fix): 11–14
bites, kills 1–3, HitFrame on 2–6 of 7–15 swings, loses 1 in 3. He stands 74–93
units from his target but takes 0.7–2.2 s from `initiateStart` to
`weaponSwing`; swings with no HitFrame carry `attackRelease`, some
`recoilStop`. Ruled out (each built, run 3 times, reverted): health, bite pace,
bite stagger, FO3's power-attack share on human NPCs (31% power: he killed 0–1
and died in all 3, at 9–11 s), blocking (Defensive 0 on every style, with FNV's
clips; he fights on FNV's DefaultCombatstyle, written as Defensive 0.374: no
block or recoil, but only 3–5 starts, 1–4 `HitFrame`s, killed 0–2 and died in
all 3 at 7.8–13.1 s, `fo4_def0_1–3`).

Neither is it his combat lines: over 12 runs 18 of 36 starts made while he
talks become swings, 8 of 25 silent ones. The `equipped` trace after each bite
is the logger re-registering, not a re-equip. No change from FO3/FNV's attack
rules either (2026-12-05, built, 3 runs each, kept as the source games' rules,
[attack pace](fo4_combat_feel.md#attack-pace)): no start cone and no cooldown,
1–3 `HitFrame`s of 9–14 swings from 4–8 starts, died in all 3 at 11–16.6 s; no
cooldown with FO4's cone set back in game (`setgs`), 1–2 of 5–8 from 2–5, died
in all 3 at 9.4–15.4 s.

Against ours before (2–6 of 8–16 from 5–12, died in 2 of 3), so he still starts
an attack only every 2–2.5 s for some other reason. Over the 9 runs his swings
land: 25 `HitFrame`s of 27 `weaponSwing`s, but only 27 swings of 49
`initiateStart`s. The loss is attack starts that never become a swing; the
disassembly session reads them as going to the ready stance, then block, recoil
or stagger. He dies after 10–12 logged bites of 2.55 on 40 health, so some
bites go unlogged (OnHit re-arms after each hit)

**Evidence:** `temp/fights/` (ttw_1–3; fo4_1–3 reach, 4–6 no stagger, 7–9 power
share, fo4_pace_1–3, fo4_cone_1–3, fo4_clips_1–3, fo4_def0_1–3; `.jsonl.gz`),
[Kendall note](fo4_opening_progression_plan.md#npc-health)

**Area:** melee: when an actor attacks, which attack, what interrupts it

**Status on 2026-12-13:** mechanism known (leads, each needs a run)

**Mechanism and levers:** **The attack clips set a floor (read from the clips'
text keys, 2026-12-05).** FO3/FNV `1hmattackleft_a`/`right_a`: `Hit` at
0.20/0.30 s and the next swing allowed at the `a:` key, 0.40/0.43 s, so a chain
hits every 0.33–0.50 s, matching TTW's shortest gaps (0.31–0.42 s). FO4
`1hm\attackstanding*`, `attackleft*`/`right*`: `HitFrame` 0.47–0.50 s,
`attackWinStart` 1.1 s, `attackStop` 1.2 s, so even a perfect chain hits every
~1.6 s (about 0.6 a second), below TTW's slowest run (0.75 a second); our best
run, one `HitFrame` per 1.7 s, is already at that floor.

FNV's own standing swings and power attacks now play for one-handed weapons,
`HitFrame` at `Hit` and `attackWinStart` at `a:` ([attack
clips](fo4_combat_feel.md#attack-clips)); the moving swings stay vanilla's. Run
3 times (2026-12-05, `fo4_clips_1–3`): back-to-back swings now hit 0.65 s apart
(before: never under 1.12 s), but he still swings only 2–5 times from 5–9
starts and died in all 3, at 9.7–13.8 s, after 12–13 bites, killing 0–2. So the
clips were not the limit; the starts that end in block, recoil, stagger or
nothing are.

Next: [the D1 plan](fo4_d1_kendall_plan.md#order). Its step 1 (from the logs):
bites and roach distance don't separate swung starts from unswung ones; even a
start that swings waits a median 0.82 s before the swing ([step
1](fo4_d1_kendall_plan.md#s1)). Step 2 (controls, 2026-12-05): with Fallout 4's
Baton he won all 3, but only because it kills a roach in one hit (11 damage
against our 4); he still landed 3 hits a fight. Officer Gomez lands 3–4 hits
against our roaches or Fallout 4's alike, so the weapon and the roaches are not
the cause ([step 2](fo4_d1_kendall_plan.md#s2)).

Step 3 (from `MeleeBehavior.hkx`): a logged "start" (`initiateStart`) is his
entry into the ready stance, not a swing. The swing waits for the AI's
`meleeattackStart`, an input event Papyrus never hears. So every unswung start
is the AI choosing not to attack. Three runs with the target, distance and
facing angle logged (fo4_aim_1–3): he died in all 3, swinging 2–4 times. The
target was always 0–7° off his facing and never changed mid-stance, which rules
out the strike cone and target switching. An uninterrupted swing still takes
1.5–3 s: 0.85–1.22 s back to the ready stance, then 0.28–2.05 s before the AI
asks again.

Staggers and block-recoils add the rest ([step 3](fo4_d1_kendall_plan.md#s3)).
Offensive 1.0 on his style (the most attack chance there is; fo4_off1_1–3,
reverted) changed nothing. He died in all 3, and the wait before each swing
stayed at 0.68–2.07 s, so the attack chance is not the lever ([step
5](fo4_d1_kendall_plan.md#s5)). The Fallout4.exe reading found several causes
([disassembly](fo4_d1_kendall_plan.md#disasm)):

- For 1.5 s after an attack ends, the attack chooser picks nothing while the
  NPC is pathing (`fCombatAttackAnimationDrivenDelayTime`).
- Our converted style falls back about six times as often as vanilla melee
  styles (CSCR Fallback 0.319 against 0.05).
- Most of his swings are directional or power swings that play Fallout 4's slow
  clips; only the plain swing plays FNV's.
- His `attackRelease`s are power swings ending, and his "recoils" are his own
  blocks.
- Bites never stagger him. His 2 s "stagger" is a crippled-leg hit reaction.

Trial: `fCombatAttackAnimationDrivenDelayTime` 0 (fo4_delay0_1–3, kept in code
for now). He survived 1 of 3 fights (6 swings, 2 kills), and his swings now
chain 0.53–1.13 s apart; he died in the other two.

Trial: plus the attack list weighted to FNV's plain swing and 31% power share
(fo4_plain_1–3, kept in code for now). He survived 1 of 3 again, killing all
three with only 4 bites, with his swings chaining 0.33–0.50 s apart as in TTW.
The other two runs were lost to his own blocks and the crippled-leg reaction.
The leg cripple ([read](fo4_d1_kendall_plan.md#cripple)) works the same way in
both games, and FNV without DT would cripple him faster (4 bites, against our
6). TTW's Kendall is spared only because `TaleOfTwoWastelands.esm` gives his
Vault 101 Security Armor DT 3, which drops a 3-point bite to 0.6.

Fallout3.esm armor has no DT, so ours writes 0.

**Accepted (user, 2026-12-06):** FO3 keeps Fallout3.esm's armor, and TTW stays
a reference, not a source. The AI rules below explain the rest (our 4.5 s
runs). The melee reference page's "D1: what explains Kendall's slow fight", on
branch `claude/mechanics-docs-c3db69` (not merged yet). Three FO4 rules FNV
lacks: a swing starts only with the target within 23.5° of facing (ATKD Strike
Angle 35 × fCombatAttackStrikeAngleMult 0.67; FNV: none, lands within 105°
inside 128 units); blocking from its own tree, ending in his own recoil
(Defensive 0 measured above: not the cause); `meleeattackStart` Recovery 3.0 s
(FNV: none; lever: Recovery 0 on an NPC copy of the list)

### <a id="d2"></a>D2: Crime: minor crimes and a victim whose allies are far away

**Issue:** [#7](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/7)

**Case:** `zz_crime/02_assault`: shoot Lucas Simms once, see whether Stockholm
joins

**What differs:** Same in both (1 run each, 2026-12-04): Lucas fights back and
Stockholm, the gate guard, joins within 30 s. The mechanism still differs: our
NPCs carry no crime faction (CRIF is dropped with the stand-in's ties and
nothing writes one from FNV), so Stockholm most likely joins as Lucas's ally
(FO4 allies join from up to 8192 units, D37), not through a crime report. A
case where the victim's allies are far or absent would tell the two apart

**Evidence:** `temp/test_queue/crime_rerun/ttw_crime`,
`temp/test_queue/crime_ours/fo3_crime`; the mechanics session's note (branch
`claude/mechanics-docs-c3db69`)

**Area:** crime: who hears about a theft or an attack

**Status on 2026-12-13:** **Passes in game (2026-12-13, `zz_crime/02_assault`
and `03_murder`):** one shot at Lucas Simms and he and Stockholm fight back,
and MegatonResidentFaction and MegatonCrimeFaction turn on the player; killing
Moira turns both too.

Not checked: a minor crime, or a victim whose allies are far away. The rule:
Track Crime hostility follows the exes. A person's murder by the player or a
teammate flags every Track Crime faction of the victim, seen or not (major
count and +30 infamy only when reported); an assault, or a creature's death,
flags only the factions the victim or a loaded detecting member shares, and is
a major count only if one was flagged; a Minor Crime weapon's assault is a
minor count and flags nothing (`FNV_MinorCrime`).

**The case failed on and off until 2026-12-30 (#260).** Over 24 tries with a
traced hit, the town turned hostile in 11 of 12 where the first shot hit, and
in 5 of 12 where he had begun to walk and it took two or more. The trace has
the hit before he draws, so he was not in combat yet. Nothing checked whether
he noticed the player: Fallout4.exe's assault handler (0xc6dab0) and
Fallout3.exe's (0x7cf270) both count only witnesses that detect the attacker,
the victim included. `02_assault` and `04_cooldown` now hold him, turn him to
the player and check `GetDetected` before the shot; `crime_assault_unseen`
(`05_minor_and_distant`) shoots him in the back and expects a calm town.
**Run on 2026-12-30:** seen, the town turned hostile in all three tries (two of
them on the third shot); unseen, one traced hit left both factions calm, and he
had not fought back after 20 s.

Gap: a creature's NPC owner is not alerted. Check: `zz_crime/02_assault`,
`03_murder` ([crime-faction](fo4_pipeline.md#crime-faction))

**Mechanism and levers:** Read in Fallout4.exe: a crime is charged to exactly
one faction, the victim's CRIF (the victim must be a member), else the stolen
item's owner's faction; Track Crime is never read. So with no CRIF an assault
charges no faction and only the victim fights, while a theft of a faction-owned
item still reaches that faction. FNV spreads anger through every Track Crime
faction of the victim.

Lever: CRIF = the NPC's first Track Crime faction (FNV keeps no separate crime
faction)

### <a id="d3"></a>D3: A warned creature never attacks

**Issue:** [#8](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/8)

**Case:** `zz_mechanics/01_aggro_warns`: a CrRadroach (radius 256) set 200
units from the player; no fight within 4 s, then one within 60 s. Run
2026-12-06: the first check passes in both games every run (the old build
attacked at once). The second is not reliable: the roach wanders in and out of
its radius in both games, TTW attacked in 1 of 2 runs (after 28 s) and ours in
0 of 2 (0 of 3 with the 2026-12-07 run; the first check passed again). TTW's
roach sat about 100 units from the player for 14 s without attacking, inside
the 128 that the FNV guard rule as read here would attack at once; that reading
is unconfirmed

**What differs:** Ours writes FNV's one aggro radius as FO4's Warn, Warn/Attack
and Attack alike, so FO4 attacks at the radius with no warning. FNV warns first
and attacks closer. 398 FNV creatures (dogs, geckos …) and 10 NPCs carry a
radius

**Evidence:** the mechanics session's crime page (same branch)

**Area:** aggression: warn before attacking

**Status on 2026-12-13:** **Still wrong in play (round 2, 2026-12-13, build
with the Warn fix, `aggro_warns`):** the roach saw the player from 188 units,
held off for 4 s as it should, then never attacked in 60 s. `aggro_attacks`
could not tell: the roach never saw the player from 80 units.

Before that: Built, not yet tested in game (other session, 2026-12-13). The
built data is right (Aggro Radius flag; 128 / 256 / 128; both packages carry
interrupt flag 0x40). The old case could not tell: `player.setpos` never moved
the player (15,-14 throughout), the roach wandered 150–315 units off, and
nothing checked that it had detected the player, which both games need. Nothing
read in Fallout4.exe stops the attack once it has. The case is rewritten
(`aggro_warns`, `aggro_attacks`) on `ThyMrMan/Found-Difs` (1f8777ca), merged
into `fo4-testing` 2026-12-13, not run.

Before that: attack fixed in code 2026-12-09, not built: FO4's guard
(0x140d236c0) counts only warnings given outside the Warn sphere, and ours
wrote Warn = Warn/Attack = R, so no warning counted and the roach never
attacked (0 of 3 runs). `aggro_radius` now writes Warn = Attack = R × 0.5,
Warn/Attack = R: warnings count between R × 0.5 and R, the attack comes after
the limit (about 16–21 s) or at once inside R × 0.5 ([warn
sphere](../commentary/record_convert_falloutnv_actors.md#warn-sphere-never-counts)).
Needs an import of every FO3/FNV plugin and a rerun of
`zz_mechanics/01_aggro_warns`

**Mechanism and levers:** **Fixed in code (2026-12-06):** `aggro_radius` writes
Warn = Warn/Attack = R, Attack = R × fGuardPackageAttackRadiusMult, the game's
own setting (0.5 in Fallout3.esm and FalloutNV.esm, exe 0.25). FNV's guard rule
(0x902c80) draws inside R, attacks at once inside R × that setting, else warns
every 5 s and attacks after 2. 408 FNV and 201 FO3 actors ([aggro
radius](../commentary/record_convert_falloutnv_actors.md#aggro-radius)). Needs a
run: walk up to a dog or gecko. Read in Fallout4.exe: inside the Attack radius
FO4 starts combat at once; outside it a Guard package warns every 5 s and
attacks after 2 warnings.

With FNV's radius in all three, every approach is inside Attack.

Lever: Warn = R, Warn/Attack = R, Attack = R × 0.5, nested like vanilla's 2000
/ 1500 / 1000 (the 0.5 rule is read in FNV, 0x902c80, [guard
rule](../reference/fallout_crime_and_aggression.md); Fallout4.esm also sets
fGuardPackageAttackRadiusMult 0.5, exe 0.25, but no FO4 reader of it is found)

### <a id="d4"></a>D4: Karma for stealing

**Issue:** [#9](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/9)

**Case:** `zz_crime/01_theft`: take Moira's whiskey, karma from 0

**What differs:** TTW (1 run): karma 0 → −5. Ours (3 runs, 2026-12-04): stays 0. FNV charges −5 for taking any owned item from a non-evil owner, seen or not;
ours charges it only if FO4 calls the taking a theft, and here it did not

**Evidence:** `temp/test_queue/crime_rerun/`, `temp/test_queue/crime_ours/`,
`temp/test_queue/2026-12-04_035934/fo3_crime`; the mechanics session's crime
page

**Area:** karma: stealing

**Status on 2026-12-13:** fixed, and passed again 2026-12-13: `fo3_crime` theft
passed (2026-12-08 evening, `temp/test_queue/2026-12-08_195126`): −5 karma for
Moira's whiskey, after failing in 7 earlier runs. Passed again 2026-12-09
(`2026-12-09_074418`) after its E met an empty crosshair in the night's run
([D81](#d81)); the case now takes the whiskey from the console (the player
activates it) and checks it is in the inventory (open: a dropped item picked
back up in an owned cell)

**Mechanism and levers:** [Steal karma](fo4_pipeline.md#steal-karma):
`F3NV_FalloutStandings.NoteItem` decides from the owner when the item is taken
(a container's own, else the cell's; a world item's own, else its cell's, noted
by F3NV.dll's `PickUpObject` hook (plugin version 5) before the game takes it;
not the player, a faction the player is in, or evil), the source games' steal
alarm rule
([crime](../reference/fallout_crime_and_aggression.md#what-follows)). FO4's
Items Stolen is no longer read, and an item a script adds is never charged.

The whiskey sits in Craterside Supply, owned by Moira's faction (cell XOWN
0001FEFD)

**Builds:** `--scripts-only` (every masterless plugin: static scripts),
F3NV.dll

### <a id="d5"></a>D5: How long anger over a crime lasts

**Finished: passes in game**

**Case:** none yet (assault, then wait 2 days, both games)

**What differs:** FNV's victim stays angry 3 days; FO4's faction enmity clears
after 24 h (the bounty stays) and its crime records after 1 day

**Evidence:** the mechanics session's crime page

**Area:** crime: how long anger lasts

**Status on 2026-12-13:** **Passes in game (round 2, 2026-12-13,
`crime_cooldown`):** Megaton's residents and MegatonCrimeFaction stay hostile
two days after an assault and forgive it after three.

Before that: built, needs a rerun: not shown to be a fault. In the 2026-12-13
run Broken Steel's "has been loaded" box was open and stopped the clock;
`04_cooldown` now stops that quest. `ExpireCrimes` reads right. What was built:
FO4's iAINumberDaysToStayAngryforCrime 3 and iCrimeEnemyCoolDownTimer 72 h from
the source's iCoolDownTimerSetting (`combat_feel.HOURS_CARRIED`);
`F3NV_FalloutStandings` keeps and ends crimes as FNV does ([how
long](../reference/fallout_crime_and_aggression.md#how-long)). Cases
`zz_crime/03_murder`, `04_cooldown`

### <a id="d6"></a>D6: Companion kills: XP when a companion lands the last blow

**Issue:** [#10](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/10)

**Case:** `zz_fo3_arena/04_companion_kill` (Jericho's unaided kill pays 0 XP)
and `zz_nv_arena/04_companion_kill` (Boone's kill of a level-14 creature pays
50 XP); not run yet

**What differs:** Our followers are teammates on FNV's follow packages (FO4's
FollowNPC template); nothing uses FO4's Followers quest, so they get no
companion alias: no essential flag, no command wheel, no stimpak healing by
keyword. FNV companions are essential outside Hardcore and have their own
wheel; FO3 followers are never essential and take fall damage (Fallout3.exe)

**Evidence:** the mechanics session's note (same branch)

**Area:** followers: death, commands, healing

**Status on 2026-12-13:** lead. Kill XP, 2026-12-12 (another session): FO4 pays
a kill only once the player's own damage reaches 40 % of the victim's Health,
and skips our by-level reward when a companion lands the last blow; FNV also
counts teammates' damage, FO3 doesn't. Fixed in F3NV.dll (`kill_xp.cpp`,
[companion kills](../reference/fallout_leveling.md#companion-kills)), not
played. Death outside Hardcore is handled (`GuardCompanions`); the wheel and
stimpak button stay with plan G13

### <a id="d7"></a>D7: NPC gunfire: how often NPCs shoot

**Issue:** [#11](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/11)

**Case:** none yet (a gunfight, shots per second per NPC; both games)

**What differs:** FO4 decides whether an NPC fires from its combat style's
Offensive: a fire chance (0.1–1 each 0.25 s), the semi-auto wait (up to 2 s)
and the burst cooldown. FNV fires on the weapon's own delay with no roll. Ours
sets Offensive from FNV's melee attack share, so a low-Offensive gunner may
fire much less than in FNV

**Evidence:** the mechanics session's ranged combat page (same branch)

**Area:** gunfire: how often NPCs shoot

**Status on 2026-12-13:** built, not settled. Run 2026-12-13 (`18_npc_gunfire`,
`temp/test_queue/2026-12-13_033757/fo3_mechanics`): with the Chinese assault
rifle Lucas fired 17 traced shots in 20 s (0.85 a second), 15 hits. There is no
source run to compare with. The semi-automatic half could not tell: he never
equipped the 10mm pistol and fired nothing.

The change: FO4's fire chance, semi-auto wait and burst settings carry FNV's
(`npc_gunfire.gunfire_settings`, `semi_auto_wait`), so an NPC fires on the
gun's own delay ([ours](../reference/fallout_ranged_combat.md#ours)). Case
`zz_mechanics/18_npc_gunfire`

**Mechanism and levers:** One CSGD field serves melee and gunfire; lever: raise
Offensive for ranged-only styles, measured by shots per second

### <a id="d8"></a>D8: NPC gunfire: accuracy by weapon skill

**Issue:** [#12](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/12)

**Case:** none yet (same gunfight: hits per shot)

**What differs:** FNV's NPC spread scales with weapon skill and stance; FO4's
only with the style's CSRA, which ours leaves at 0.75 for every style, so
skilled and unskilled gunners aim alike

**Evidence:** ranged combat page

**Area:** gunfire: NPC accuracy

**Status on 2026-12-13:** built, not settled: 15 of 17 traced shots hit in the
automatic case of 2026-12-13, with no source run to compare with, and the
pistol case fired nothing ([D7](#d7)).

The change: the style offset is 0 and `npc_gunfire.NpcSway` (on the combat
rules perk) widens an NPC's cone by FNV's Min Spread + skill share ×
fNPCMaxGunWobbleAngle ([ours](../reference/fallout_ranged_combat.md#ours)).
Case `zz_mechanics/18_npc_gunfire`

**Mechanism and levers:** Lever: CSRA per style or actor from FNV's skill (a
mapping still to choose)

### <a id="d9"></a>D9: NPC gunfire: one-second bursts from automatics

**Issue:** [#13](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/13)

**Case:** none yet (an NPC with an automatic weapon)

**What differs:** FNV fires 1 s bursts with 1 s pauses; FO4 bursts by recoil,
up to continuous fire for a recoilless gun

**Evidence:** ranged combat page

**Area:** gunfire: automatic bursts

**Status on 2026-12-13:** built, not settled: 17 traced shots in 20 s in the
2026-12-13 run ([D7](#d7)); burst and pause lengths were not read from the
trace.

The change: automatics burst fAutomaticWeaponBurstFireTime and pause
fAutomaticWeaponBurstCooldownTime, FNV's 1 s and 1 s
(`npc_gunfire.gunfire_settings`). Case `zz_mechanics/18_npc_gunfire`

### <a id="d10"></a>D10: Own-rig creatures lose limbs and explode

**Issue:** [#14](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/14)

**Case:** none yet (kill an own-rig creature with a big gun)

**What differs:** Own-rig creatures never lose a limb or explode:
`rig/records.body_parts` keeps only the hit-reaction flags (0x06), dropping
Severable, Explodable and On Cripple. FNV's sever at 50 % and explode at 75 % ×
part % on a kill

**Evidence:** the mechanics session's injury page (same branch)

**Area:** injury: gore on creatures

**Status on 2026-12-13:** fixed in code on `ThyMrMan/Found-Difs` (6d475acf),
merged into `fo4-testing` 2026-12-13, built 2026-12-13, not played: each limb
FNV cuts or blows up gets its own mesh segment, wound caps, and FNV's flags,
explode chance, debris, explosions and gore model; the scaled chance is written
per part in place of iCombatExplodePartChance (fo4_own_rig.md#gore,
reference/fallout_injury.md)

**Mechanism and levers:** Lever: keep the template's gore flags where the rig
has limb models, else FNV's part flags and explode % (needs limb models and
debris)

### <a id="d11"></a>D11: Gore chances on people

**Issue:** [#15](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/15)

**Case:** data, 2026-12-04: GMSTs of Fallout4.esm, Fallout3.esm and every
plugin of the FO3 profile. In game: `zz_fo3_arena/01_settings` and
`zz_nv_arena/01_settings` read iCombatDismemberPartChance 50 and
iMessTorsoExplodeChance 10; not run yet. The gore rate has no case: no step
picks the body part a killing hit lands on, and FO4's death roll never explodes
a human part, so no rate seen in FO4 has one source value to compare with

**What differs:** FO4's ESM sets iCombatExplodePartChance 0 and
iCombatDismemberPartChance 20; Fallout3.esm sets 75 and 50 (FNV the same). None
of our plugins overrides them, so FO4's apply and humans gib less too

**Evidence:** injury page; the GMST read

**Area:** injury: gore chances

**Status on 2026-12-13:** fixed and built (plugin checked 2026-12-08: dismember
50, explode 75 in both games): the source's dismember, explode and torso
explode chances are written ([carried
settings](fo4_combat_feel.md#carried-settings))

### <a id="d12"></a>D12: Player limb damage is halved, as in the source

**Issue:** [#16](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/16)

**Case:** data, 2026-12-04 (as D11). In game: the `01_settings` cases of
`zz_fo3_arena` and `zz_nv_arena` read fCombatPlayerLimbDamageMult 0.5; not run
yet

**What differs:** fCombatPlayerLimbDamageMult is 1.0 in FO4 and 0.5 in
Fallout3.esm, and no plugin of ours overrides it, so the player's limbs take
twice the damage (that the source game applies it to the player is from the
page, not confirmed)

**Evidence:** injury page; the GMST read

**Area:** injury: player limbs

**Status on 2026-12-13:** fixed and built (plugin checked 2026-12-08):
fCombatPlayerLimbDamageMult 0.5 written ([carried
settings](fo4_combat_feel.md#carried-settings))

### <a id="d13"></a>D13: Crippled legs slow the player

**Issue:** [#17](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/17)

**Case:** none yet (cripple an NPC's leg, watch it run)

**What differs:** FNV slows an NPC with crippled legs to 0.85 / 0.75; FO4 limps
on one crippled leg and knocks the NPC down on two until a leg heals (read in
Fallout4.exe), so ours is harsher, not full speed. Arms: FO4 drops an NPC's
weapon when its right arm is crippled; the player never drops theirs, and FO4
has no left-arm or two-handed rule as FNV does (Fallout4.exe)

**Evidence:** injury page; FO4 combat page

**Area:** injury: crippled NPC legs and arms

**Status on 2026-12-13:** Player's crippled legs built; `12_settings` read 0.85
and 0.75 in game (2026-12-13), the speed itself is not measured:
fPlayerMobilityOneLegCrippledSpeedMult 0.85 / BothLegs 0.75 from the source
exes (Fallout4.exe 0xddc9a0 reads one leg vs two), both games. NPCs stay FO4's:
a limp on one leg, knockdown on two (FO4 has no NPC leg speed); arms unchanged
([speed](../reference/fallout_player_stats.md#speed-ours))

### <a id="d14"></a>D14: V.A.T.S.: the hidden critical meter stays empty

**Issue:** [#18](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/18)

**Case:** none yet (V.A.T.S. hits, then a crit)

**What differs:** FO4's hidden crit meter still fills: `CRIT_CHARGE` zeroes
only Base and Mult, CRDT Crit Charge Bonus gets FNV's Crit % Mult, and
fVATSCriticalChargeBonusMult stays 1.0, so each V.A.T.S. hit adds about 1.
FO3's crit chance also shrinks with weapon condition (Fallout3.exe); ours does
not check whether that carries

**Evidence:** the mechanics session's V.A.T.S. page

**Area:** V.A.T.S.: criticals

**Status on 2026-12-13:** All three charge settings read 0 in game (New Vegas
`settings`, round 2, 2026-12-13); no V.A.T.S. hit was made. meter fixed and
built (plugin checked 2026-12-08: the new setting and FO4's Base and Mult all 0
in both games): fVATSCriticalChargeBonusMult (an exe-only setting) is written 0
beside Base and Mult, so no hit charges it ([crit
meter](fo4_pipeline.md#crit-meter)).

Open: FO3's condition term, which needs a keyword per condition tier and a
multiplying perk entry (same link)

**Mechanism and levers:** `--import-only` (FO3, FNV and their DLCs: the
settings)

### <a id="d15"></a>D15: Action points

**Finished: passes in game**

**Case:** data, 2026-12-04 (as D11); `zz_mechanics/04_action_points` (75 at
Agility 5; not run yet)

**What differs:** AP pool and regen are FO4's: fAVDActionPointsBase 60, Mult 10
(110 AP at Agility 5) against Fallout3.esm's 65 and 2 (75 AP; FNV 80 by the
page). Regen: Fallout3.exe restores a flat 4 AP a second (read in the exe by
the mechanics session); FO4 restores 6 % of max a second, 6.6 at 110 AP, 1.65×
FO3's; FNV about 4.8 at 80 AP. No plugin of ours overrides them

**Evidence:** V.A.T.S. page; the GMST read

**Area:** V.A.T.S.: action points

**Status on 2026-12-13:** pool fixed and built; in-combat regen fixed and built
2026-12-09 (`zz_mechanics/12_settings` read the values in game,
`temp/test_queue/2026-12-09_032433`): fCombatActionPointsRegenRateMult 1
(FO3/FNV don't slow regen in combat, Fallout3.exe 0x7f1ce0; FO4 exe 0.75).
FO3's flat 4 AP a second is not writable: FO4 regenerates a percentage of max
AP, which gives 4.0–5.1 a second on FO3's pool

**Mechanism and levers:** Lever: FO3's regen

### <a id="d16"></a>D16: V.A.T.S.: 95 % cap, and half chance against a cloaked target

**Issue:** [#19](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/19)

**Case:** none yet (V.A.T.S. at long range and sneaking). No story step can
read it: no step reads the chance V.A.T.S. shows, and the cap and cloak factor
reach F3NV.dll as script properties, not settings the console reads

**What differs:** FO4 has no 95 % hit cap and no stealth halving; FNV's
spread-area model is replaced by FO4's terms plus our skill term

**Evidence:** V.A.T.S. page

**Area:** V.A.T.S.: hit chance

**Status on 2026-12-13:** fixed in code (F3NV.dll 7), built 2026-12-13, not
played: a cloaked target's chance × fVATSStealthMult, then the fVATSMaxChance
cap, before Mod VATS Hit Chance perks, as FNV orders them; Enhanced Sensors
(entry 69) skips the halving through the helper's VatsSeesCloaked
([ours](../reference/fallout_vats.md#vats-ours)). FNV's spread-area model stays
FO4's

### <a id="d17"></a>D17: Settings where Fallout 4's value still runs

**Issue:** [#20](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/20)

**Case:** data, 2026-12-04: `fo4_settings_diff`; `zz_fo3_world/01_settings`
and `zz_nv_world/01_settings` (not run yet): the carried settings no other case
reads, at the source's value (`check`), and the open groups (`unmet`, listed
by the report until carried)

**What differs:** Of the numeric settings the original master sets, Fallout 4's
own value runs for 71 in Fallout 3 and 76 in New Vegas, and 266 / 297 fall to
FO4's exe default (values not read yet). Our plugins carry one. Grouped by what
they change in [settings](#settings); D11, D12 and D15 are three of them

**Evidence:** `temp/settings_fo3.md`, `temp/settings_fnv.md`

**Area:** game settings

**Status on 2026-12-13:** partly fixed and built (plugin checked 2026-12-08):
the settings read alike (gore, limbs, AP, XP, carry, falls, jump) carry the
source's values ([carried settings](fo4_combat_feel.md#carried-settings));
chatter, barks, detection, death force, armor, difficulty, pickpocket, aim and
the 266 / 297 exe defaults open

**Mechanism and levers:** Each other group needs its formula checked in
Fallout4.exe first

### <a id="d18"></a>D18: Leveling, the level cap and XP

**Finished: passes in game**

**Case:** data and code (the mechanics session's leveling page)

**What differs:** Leveling: the XP formula is the same in all three games, but
iXPBumpBase is 75 in FO4 against 150, so level 10 needs 4,500 XP instead of
7,200. There is no level cap (FO4 has no setting; FNV 30, FO3 20 without Broken
Steel). The Educated perk gives no skill points (entry point 10 dropped,
`TopUp` adds nothing; fo4_perks.md says otherwise). Intelligence is not clamped
to 10. Kill XP follows FO4's rules: 25 % of Health against FNV's 40 %, plus 3 %
per Intelligence. The level-up menu waits for the player instead of opening at
once

**Evidence:** leveling page (same branch)

**Area:** leveling and XP

**Status on 2026-12-13:** **Passes in game (2026-12-13, `14_leveling`): cap 30,
no XP at the cap, the level-up menu opens.** Rules built in f3nv-0.27 (kill XP
tiers, cap, INT clamp, level-up menu). Cap fixed in code 2026-12-09, built
since: every FO3 DLC build wrote its own `FNV_MaxCharacterLevel` (20), so Zeta,
loading after Broken Steel, put the cap back to 20 and the level-29 XP check
got nothing; now only a DLC whose own GMSTs set iMaxCharacterLevel writes it
([cap](../reference/fallout_leveling.md#cap)). The level-up menu opened over a
talk begun while it prepared (nv_story, f3nv-0.28): the last wait now counts
the dialogue menu ([menu](../reference/fallout_leveling.md#menu-at-once)),
`--scripts-only`.

A second cap bug, fixed in code 2026-12-12 by another session: the built
BrokenSteel.esm had no `FNV_MaxCharacterLevel`, dropped as a master record the
build alone had changed; the global now counts as one Broken Steel holds. Both
are in the build that passed. Companions' kills: see [D6](#d6)

**Mechanism and levers:** Levers: a cap needs Papyrus; Educated needs its
points added

### <a id="d19"></a>D19: Sleep, waiting and travel

**Issue:** [#21](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/21)

**Case:** data and code (the mechanics session's sleep, wait and travel page);
`zz_mechanics/02_time_scale` (TimeScale 30; not run yet)

**What differs:** Time: waiting needs a chair in FO4, while the original waits
anywhere the rules allow, and nothing of ours restores it. Well Rested is cast
twice on a player-owned bed: vanilla's sleep quest runs in our build and its
`PlayerSleepScript` casts FO4's `WellRested` beside our converted
`PlayerBedSCRIPT` (whether the two stack is unchecked). Respawn and restock
followed FO4: cells after 7 days (FO3 and FNV 72 h, read; built under
[D33](#d33)), vendors every 2 days. A day lasted 72 real minutes (FNV 48);
fixed in code, not built: `F3NV_NewGame` sets the source game's TimeScale 30
(`hardcore.time_scale`), a new game only.

Fast travel time has the same shape (FO4: distance ÷ the player's walk speed
92.55, scaled by TimeScale; 10,000 units ≈ 0.6 game hours), but FNV also heals
for each whole hour traveled

**Evidence:** sleep, wait and travel page (same branch)

**Area:** waiting, sleep, respawn, travel

**Status on 2026-12-13:** day length fixed and built (TimeScale 30,
`FNV_NewGame`'s SourceTimeScale in both plugins, plugin checked 2026-12-08;
`time_scale` passed in game on FO3). Well Rested twice: fixed in code
2026-12-09, built 2026-12-13, not played: `F3NV_NewGame` stops FO4's
`PlayerSleepQuest` (property `SleepBonus`) when the source game starts and on
every load once it is under way, leaving the source's `PlayerBedSCRIPT` as the
only source; the two did stack (both XP perks are Mod Experience ×1.1, about
+21 %, inferred) ([Well
Rested](../reference/fallout_sleep_wait_travel.md#well-rested)).

Respawn fixed under [D33](#d33) (72 h, read). Waiting anywhere, vendor restock
days and travel healing open

**Mechanism and levers:** Levers: a wait hotkey cannot open FO4's wait menu
without furniture, so it needs a native or a portable seat

### <a id="d20"></a>D20: Prices, discounts and currency

**Issue:** [#22](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/22)

**Case:** data and code (the mechanics session's barter page)

**What differs:** Trading uses FO4's prices: buying costs 2.0–3.35× an item's
value by Charisma, against FNV's 1.10–1.55× by the Barter skill; selling pays
0.29–0.5× against 0.45–0.90×. `ShowBarterMenu N` drops N, so reputation and
quest discounts are lost (41 uses across FNV, FO3 and two DLCs). Chips and
Caravan money are priced by FO4's factor, where FNV exempts them. Vendors take
stolen goods by our VENV; FNV's own rule is not read

**Evidence:** barter page (same branch)

**Area:** prices, discounts, currency

**Status on 2026-12-13:** fixed: `zz_mechanics/09_barter_prices` passed
(2026-12-09, `temp/test_queue/2026-12-09_005739`): Moira sells a Stealth Boy at
146 and 119 and buys one at 54 and 81 (Barter 20, 80), FO3's formula.
fBarterMin/Max set to 1 and fBarterBuyMax/SellMax to 1, so FO4's factor is 1 and
its limits are value; the combat rules perk prices by the player's Barter with
the source's own fBarter* settings (Fallout4.exe 0x6c9020 against FalloutNV.exe
0x649050/0x72ed00, Fallout3.exe 0x601900/0x916ef0); ShowBarterMenu N reaches
TES4Polyfill.ShowBarterMenu, held in BarterShift while the menu is open (FNV
62, FO3 40, GRA 23 calls with an N); FO3 Master Trader converts ([barter
prices](fo4_pipeline.md#barter-prices)).

Open: chips and Caravan money still take the skill factor (FO4 barter entries
cannot test the item); the stolen-goods rule is suspect

**Mechanism and levers:** Levers: set fBarterMin and fBarterMax to span FNV's
range; a perk on entry points 8 and 0x3C, scaled by our Barter actor value,
matches the skill; pass N to `TES4Polyfill.ShowBarterMenu` and apply it as a
temporary perk while the menu is open

### <a id="d21"></a>D21: Pickpocketing, hacking and lockpicking by skill

**Issue:** [#23](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/23)

**Case:** data and code (the mechanics session's lockpick, hacking and
pickpocket page)

**What differs:** The lock's sweet spot is FO4's 16° to 4° on four tiers
against 43.7° to 2.7° on five levels, a pin doesn't last longer with Lockpick
(FNV only), and there is no force lock. A hacking lockout is a 10 s timer in
FO4 but permanent in FNV, and FNV's word count falls from 20 to 5 as Science
passes the requirement. Pickpocketing reads FO4's actor values, not our Sneak,
charges 4 points per unit of weight, and caps at 0–90 against FNV's 5–85. Locks
pay 5–20 XP against 20–60. Picking an owned lock or a pocket costs no karma
(−5 in both games). The sweet spot growing with skill, as this row first said,
was wrong: both games' lengths are equal at either end of the skill range

**Evidence:** lockpick, hacking and pickpocket page (same branch)

**Area:** locks, terminals, pickpocketing

**Status on 2026-12-13:** partly fixed and built 2026-12-09
(`zz_mechanics/12_settings` read the values in game,
`temp/test_queue/2026-12-09_032433`): pickpocket ActorSkillBase 40,
TargetSkillBase 0, AmountMult −0.5, Min 5, Max 85, WeightMult 0 (Fallout4.exe
0x6c9630 sums the same terms as Fallout3.exe 0x57e0a0); lock XP
fLockpickXPReward Easy–VeryHard 30/40/50/60 ([carried
settings](fo4_combat_feel.md#carried-settings)). The rest is fixed in code
2026-12-14, not built or played: the sweet spot, pin time, word count and
length, hacking lockout, lock and hacking XP by the five levels, both actors'
Sneak in the pickpocket chance, Force Lock, and −5 karma for an owned lock, an
FO3 terminal hack and a picked pocket ([ours](../reference/fallout_lock_hack_pickpocket.md#ours)).
Needs `F3NV.dll` version 16. `GetLocked` is 2 again for a broken lock or a
terminal that locked the player out, and 1 for a key-only door
([states](fo4_pipeline.md#getlocked-states))

**Mechanism and levers:** `locks.cpp` redirects the calls where FO4 reads each
number, for converted references; Force Lock is a perk Activate choice

### <a id="d22"></a>D22: Explosions fall off from the center

**Issue:** [#24](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/24)

**Case:** `zz_nv_arena/07_explosion_falloff` (Grenade Rifle: blast center,
half radius, knockdown) and `zz_fo3_arena/06_explosion_falloff` (Missile
Launcher: center and half radius), not run yet. An explosion copy's id is made
from FNV's explosion and its stand-in together, which `{Plugin.esm:id}` does
not look up, so the cases fire a weapon at one target with a second at half
the radius ([damage cases](fo4_story_tests.md#damage-cases)).
`zz_nv_arena/08_explosion_knockdown` places two of Fallout4.esm's own
explosions on Doc (Knock Down – Always, then By Formula at 83 % of his base
Health) to tell whether Fallout 4 checks the formula before or after the hit
lands

**What differs:** Explosions hit harder near the center: `blast` keeps a scaled
inner radius, inside which FO4 deals full damage, while FNV's falloff starts at
the center. EXPL flags are the FO4 stand-in's, not the original's: 48 FNV
explosions knock down by formula and 14 always, and 20 ignore line of sight. A
mine's delay ignores the victim's Explosives skill (FNV's grows with it; not
confirmed). Mine triggering matches

**Evidence:** explosives page (same branch)

**Area:** explosions, mines, grenades

**Status on 2026-12-13:** fixed and built (plugin checked 2026-12-08: FNV 64,
FO3 53 explosion copies, inner radius 0, flags as the source): explosion copies
write inner radius 0 (28 of Fallout4.esm's 86 damaging explosions do) and take
FNV's flag bits 1–6, the knockdowns, line of sight and push-source among them
([explosion falloff](fo4_pipeline.md#explosion-falloff)).

Open: the mine delay by Explosives skill (not fixable by data)

**Mechanism and levers:** `--import-only` (FO3, FNV and their DLCs)

### <a id="d23"></a>D23: Radiation sickness and addiction

**Issue:** [#25](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/25)

**Case:** data and code (the mechanics session's chems and radiation page)

**What differs:** Radiation sickness costs no SPECIAL: RADS is dropped, so
200–800 rads take no Endurance, Agility or Strength, and FO4 cuts max Health by
0.1 % per rad instead (at 400 rads, 60 % Health left, where FNV costs END −2
and AGI −1). Death at 1000 matches. Addiction uses FO4's +25 odds, where FNV
sums each chem's own monitor (Jet: 30 a dose for 30 h, two doses safe), and
every converted addiction ramps like Jet. The Pip-Boy has no way to spend a
stimpak on one limb. Stimpaks didn't scale with Medicine: read and fixed under
[D36](#d36)

**Evidence:** chems and radiation page (same branch)

**Area:** radiation, addiction, healing

**Status on 2026-12-13:** **Round 2 (2026-12-13, F3NV.dll 14): the sickness
passes in both games, max Health included. Whether addiction works is not
known: the case asked the wrong question.** `HasSpell` reads only the spells an
actor was given, and its base's and race's (Fallout4.exe 0x140ce1960). The roll
casts the withdrawal spell, and the game itself looks for an addiction among
the active effects (0x140b8c370). So the six-Jet check fails even when the
player is addicted, and the two-Jet check passes whatever happens. The right
check is `HasMagicEffect` on `CA_AddictionEffect` {Fallout4.esm:02A74C} or
`abAddictionCount` {Fallout4.esm:1EB997}: 0 after two Jets, 1 after six.

Both cases ask for `abAddictionCount` since 2026-12-13, not run yet.

Before that: **Sickness passes in game (2026-12-13, `16_radiation`):** 450 rads
cost Endurance 2 and Agility 1, and both come back with the rads gone. That
run's max Health failure was the case's (170 is FO3's own value at Endurance 3,
level 2), corrected, not rerun.

Built: each RADS stage's losses ride an ability held to its range of rads, and
FO4's max-Health cut is off below the top stage (`spike/radiation_sickness.py`,
[sickness](../reference/fallout_chems_radiation.md#sickness-ours)); per-chem
addiction odds through UMON
([addiction](../reference/fallout_chems_radiation.md#addiction-ours)).

**Without F3NV.dll 13 no converted chem with a monitor can addict** (read in
Fallout4.exe; the runs' six-Jet check proves nothing, see above). FO4 drops the
new dose's magnitude where Fallout 3 adds it, so the monitor stays at 30, under
the threshold of 70; 24 built chems (Fallout3.esm 8, FalloutNV.esm 15,
DeadMoney.esm 1), none over 30 ([read in both
exes](../reference/fallout_chems_radiation.md#monitor-no-sum)). Fixed in code
2026-12-13 (`fo4_runtime/fo4_condition/addiction.cpp`, F3NV.dll 13, 97e696ee,
merged into `fo4-testing`), installed in the mod list 2026-12-13 (F3NV.dll 14),
not played: the call at 0xb8cb27 returns old + new for a converted chem;
vanilla chems keep FO4's rule.

Cases `zz_mechanics/16_radiation`, `17_addiction`,
`zz_nv_mechanics/05_radiation`, `06_addiction`

**Mechanism and levers:** Levers: abilities by rads from the RADS stages;
per-chem addiction odds

### <a id="d24"></a>D24: Local radio stations stay local

**Issue:** [#26](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/26)

**Case:** run, 2026-12-04: FO3 quest sweep (`fo3_wide_run.log`);
`zz_fo3_world/00_radio` and `zz_nv_world/00_radio` (not run yet): tuned to the
Vault 101 PA or the Ultra-Luxe lounge, `IsPlayerListening` is 1 inside and 0
out in the Wasteland

**What differs:** The Vault 101 PA system's lines play in every quest across
the Capital Wasteland. FO3 authors its two references Linked Interiors (the
outside broadcast is a separate 25,000 radius reference), but `radio.xrdo_data`
made every range type other than Radius ignore distance, and `placements` moved
them into the worldspace. Also hits FO3's two HD house radios and FNV's two
local stations

**Evidence:** `fo3_wide_run.log` (PA lines in almost every quest's dialogue
tail); Fallout3.esm XRDO census

**Area:** radio

**Status on 2026-12-13:** fixed and built (plugin checked 2026-12-08: both
`FNV_RadioVault101` references stay in their interiors at reach 17800, distance
flag off, the outside broadcast its own 25,000 reference; FO3's Tenpenny and
Megaton radios and `MQ04RadioBroadcast` local too)

**Mechanism and levers:** Local stations now stay in their cell with
Fallout4.esm's widest interior radius ([radio](fo4_radio.md#transmitters))

### <a id="d25"></a>D25: Crash in the menu text code after a talk closes

**Issue:** [#27](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/27)

**Case:** run, 2026-12-04: FO3 quest sweep, MS02

**What differs:** The game crashed one step after the route killed Uncle Roe
(`.kill`) for MS02 stage 50: an access violation in the HUD's Scaleform text
(`FileOpener::OpenFileEx` under `TreeText::SetWordWrap`, HUDMenu on the stack),
with a Papyrus tasklet and our reference 08023FBE beside it. The game had been
up 2 h 23 m (5.4 GB private memory); every earlier crash on this laptop came
within 10 minutes A second crash at the same spot came in MS05 after 46
minutes, one step after a talk with Sierra Petrovita, so it is neither the long
session nor Roe.

Likely cause: the test bridge (`fo4_runtime/fo4_test/bridge`) ran its menu
commands (`invoke`, `call`, `button`, `close`) on the main thread, and the
route harness reads the HUD crosshair with `invoke` many times a talk;
Scaleform belongs to the UI thread (F4SE `AddUITask`, as our Hardcore HUD uses)

**Evidence:** `temp/route_sweep/ms02_crash/`, `temp/route_sweep/ms05_crash/`
crash logs

**Area:** test harness, not the game

**Status on 2026-12-13:** fixed and built (`cleanroom_ui` 9308c8e, pinned in
`fo4_runtime/dist/cleanroom_ui.txt`): no crash in the 5 jobs of 2026-12-08
evening or the 5 runs of 2026-12-09; the crash was intermittent, so more runs
are needed before calling it fixed. The fault is Scaleform's free list (a write
through a garbage link at +8 of freed memory), not text layout;
`OpenFileEx`/`SetWordWrap` are only the nearest symbols. The freeze's per-frame
task called `UI::GetMenuOpen("DialogueMenu")` on a job thread, and
CommonLibF4's `RefCountImpl::AddRef` increments the raw count, not its atomic
(`++refCount` beside `TAtomicRef myRefCount`; the shipped DLL's inlined `inc`
at RVA 0x12ee0 has no `lock`).

A lost increment frees the menu under the UI as it closes. That is why it needs
the freeze on and comes right after a talk closes, whatever the thaw's size or
pace.

Fix: the freeze reads a flag set by a `MenuOpenCloseEvent` sink (UI thread),
`PauseWhileChoosing` runs as a UI task, and
`dll/patches/commonlibf4-refcount.patch` makes `AddRef` atomic.

Earlier: the UI-task bridge (`F3NVTest.dll` built 2026-12-04 08:44) was pushed
with the wide run of 2026-12-04, and the same crash came in the FO3 opening
(`cg02_amata`, after "I really have no idea…", 10 min up, 7.9 GB private, 11.4
of 13.7 GB physical used;
`temp/test_queue/2026-12-04_220212/fo3_opening/logs/evidence/game_1/`)

**Mechanism and levers:** The bridge theory was wrong: the crash outlived it.
All 3 crashes faulting in Scaleform's `OpenFileEx` came after f3nv-0.17
(2026-11-29) turned on the bystander freeze, the only Cleanroom code change
then. None of the November crash logs in `temp/` has it. Each came after a
talk's menu closed, two within 1 s of a thaw (14 and 3 actors, with
`BSScaleformTranslator` on the stack). The freeze paused every bystander's
voice (`EnableAI(false, true)`), which vanilla does in one cutscene
(`MQ203Script`) of 30 calls. Freezing without pausing voices (built 2026-12-06)
did not fix it: the crash came again 0.5 s after the cg02 Amata talk thawed 14
actors, on the thread that ran the thaw (`temp/test_queue/2026-12-06_rerun3/`).

The voice theory was wrong. The thaw at the menu's close stays the lead.

A/B, 2026-12-06: with the freeze on, 1 of 2 openings crashed at the cg02 Amata
talk's end and the other stalled at Mrs. Palmer's scene; with
`bFreezeBystanders=0`, 2 of 2 passed both
(`temp/test_queue/2026-12-06_nofreeze/`). It points at the freeze, but 2 runs a
side can't prove it. Census of the 225 thaws in `temp/test_queue/` logs (77 of
10 to 29 actors): only the cg02 Amata talk's end (14 actors) was followed by a
crash. A big thaw alone is not the trigger; what follows it there is. Freeze
on, the party's held chatter (topic 000954F7: Gomez, Palmer, Overseer, Kendall)
starts within 1.3 s of that thaw, two lines in the same frame, beside the
Grognak item notice.

Freeze off, no bystander speaks for 4 s after. Palmer, whose next scene stalls,
is in that burst. The freeze's per-frame code runs where F4SE's task pump runs,
after the engine's message queue in the `NonRendersafeAI` frame job and at the
frame start, on BSJobs workers. The UI job (`ProcessMessages`, then
`AdvanceMenus`) is queued separately from `TESAnim`, so only `AddUITask` work
is ordered with the menus. A gradual thaw (all within 1 s, built 2026-12-06)
passed the Amata talk's end in 2 of 2 openings, with no crash
(`temp/test_queue/2026-12-06_thaw/`).

The Palmer stall is separate, and not the freeze's alone. In the stall, her
scene FNV_Shared_Scene2142 reaches its player-dialogue phase, but the game
never calls the menu's `SetButtonText`/`ShowButtonHelp`, so the menu stays
empty. Every step before that matches a passing run, timings included. A HELLO
bark (000954F7) before her talk looked like the trigger in the first 5 runs but
is not: 3 later runs had it and passed. Console state at the stall
(`IsTalking`, `IsInDialogueWithPlayer`, AI procedure for Palmer, the Overseer
and Gomez; the chat quest not running) matches passing runs
(`temp/test_queue/2026-12-06_palmer_probe*`).

Freeze on, Palmer stalled in 3 of 9 runs; freeze off, 0 of 7. But one
freeze-off run stalled the same way at Amata's player-dialogue phase
(FNV_Shared_Scene2176;
`temp/test_queue/2026-12-06_palmer_nofreeze/palmer_nofreeze_1`), so it is an
intermittent engine-side failure to offer a scene's player choice
([D78](#d78)). Every run here from 2026-12-05 on, the A/B and the thaw runs
included, waited at `sgtm` about 1.8e9 in each `until` (the harness bug in
D78); the crash of 2026-12-04 came before it.

FNV, 2026-12-07 (`temp/test_queue/2026-12-07_wide2/nv_story/`, VMQ02, after a
talk with Caesar): the same `OpenFileEx` crash 0.3 s after a thaw of 8 actors
at once. The laptop's FNV mod still had the 2026-11-29 DLL (a queue job's
`push` sends only its own profile's mods, and no FNV job had one), so FNV never
ran the gradual thaw; it is the fourth crash within about 1 s of an all-at-once
thaw. Sent the gradual thaw, the same FNV story ran 24 thaws (up to 23 actors)
through VMQ02 and VMQTops with no crash
(`temp/test_queue/2026-12-07_wide3/nv_story/`).

FNV, 2026-12-07 23:57 (`temp/test_queue/2026-12-08_nvrest/nv_bottles/`):
another Scaleform crash, not after a thaw: 2 min 19 s after launch, on the
`moveto` behind the saloon while FO4's add-on boxes (Gun Runners' Arsenal, Dead
Money) come up; the stack is `UIMessage` and `Scaleform::Render::ImageBase`
destructors, the fault in freed memory (0x036F342C4058).

FNV, 2026-12-08 00:14
(`temp/test_queue/2026-12-08_nvrest/nv_story_from_vmq02/`, VMQ02 stage 40,
after a talk with Caesar, up 16 min): the `OpenFileEx` crash again **with** the
gradual thaw: talk 11 ended at 00:14:02.79, "thawing 8 actors over 1.0 s", 2
thawed, crash 00:14:04. So spreading the thaw does not prevent it; what all 4
`OpenFileEx` crashes share is a talk or scene ending 1–2 s before. FO4's
Nuka-World `DLC04MQ00RadioScript.OnTimerGameTime` failed on None objects at
00:14:02 too, but it fails all through FNV runs and was not near the FO3
crashes, so it is not the trigger.

FO3, 2026-12-08 02:13:59 (`temp/test_queue/2026-12-08_wide/fo3_opening/`, after
`cg02_butch`, up 11 min): `OpenFileEx` again, 0.5–1.5 s after Butch's talk
(talk 8) closed and mid-thaw; 5 of 5 `OpenFileEx` crashes now follow a talk's
close within 2 s. A checkpoint save (Papyrus "VM is thawing") came 1 s before
this one, but the others' last saves were 51 s, 14 min and 17 min before, so
saves are not it.

A/B 2, 2026-12-08 (`temp/test_queue/2026-12-08_nofreeze/`): 3 FO3 openings with
`bFreezeBystanders=0`, no crash (failures were D78, D82 and the intercom). With
the 2026-12-06 pair, freeze off is 0 crashes in 5 openings; freeze on, the
opening crashed in 4 of the runs listed here (12-04, 12-06 twice counting the
A/B, 12-08). That points harder at the freeze's thaw at a talk's close. Note
for repeating it: `fo4_laptop push` sends only files newer here, so the
restored ini needs its time refreshed (`touch`) before the push

### <a id="d26"></a>D26: Broken Steel's stale MQ09 scripts

**Finished: fixed**

**Case:** run, 2026-12-04: FO3 quest sweep, MQ09

**What differs:** Every MQ09 stage fragment fails ("Method # not found", stages
1–200), so none of their bodies run. Fallout3.esm's scripts (Dec 3) call the
new `TES4StageBegan` / `TES4StageEnded` on `FALLOUT3_MQ09Script`, but Broken
Steel ships its own `FALLOUT3_MQ09Script.pex` (Nov 26, before the hooks), which
loads last and lacks them. Any quest script a DLC overrides goes stale the same
way when its master's scripts change shape

**Evidence:** `fo3_wide_run.log`; `TES4StageBegan` count in the two `.pex`
files under `output/fo4_cache/ba2/` (1 in Fallout3, 0 in both Broken Steel
folders)

**Area:** quest scripts across plugins

**Status on 2026-12-13:** fixed: Broken Steel's 2026-12-07 build has
`TES4StageBegan` in its `FALLOUT3_MQ09Script.pex`, as Fallout3's does (checked
2026-12-08). The build plan (`fo4_import.pipeline.build_plan`,
[plan](fo4_plugin_layout.md#build-plan)) now keeps a dependent waiting while
its master needs a build: checked 2026-12-08, it reads `Fallout3.esm: build`,
`BrokenSteel.esm: after (Fallout3.esm)`

**Mechanism and levers:** Rebuild Broken Steel's scripts (and any DLC that
overrides a Fallout3 quest script) after Fallout3's: `build_plan --run` does
it, masters first

### <a id="d27"></a>D27: Recurring script errors

**Issue:** [#28](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/28)

**Case:** run, 2026-12-04: FO3 quest sweep

**What differs:** Recurring Papyrus errors outside the quests under test:
`fALLOUT3_DLC05MZ1QuestScript.OnTimer` Disable() on None (33),
`FALLOUT3_EnclaveBroadcastEffectSCRIPT.GetTargetActor` unbound (22),
`fALLOUT3_DLC04MQ01SCRIPT.OnTimer` Kill() on None (13 lines, up to 72 errors a
minute), `f3NV_ConditionPlayer.Worn` / `OnHit` None (11 each),
`F3NV_TraceScene.IsPlaying` / `GetOwningQuest` unbound (9 each), and single
ones (MQ01 Behemoth PlayIdle None, a super mutant's EquipItem refused by race,
Doctor Li Say None)

**Evidence:** `fo3_wide_run.log` (`check errors` lines)

**Area:** scripts

**Status on 2026-12-13:** **Fixed in code and merged (5d5f614b), built
2026-12-13, not played** (read from the round of 2026-12-13's logs, 83,767
lines). (1) An ActorBase property on an activator, door or container script was
filled before the build makes actors and stayed None: 35 in the installed
plugins (FO3 5, FNV 17, Anchorage 1, Broken Steel 3, Point Lookout 2, Zeta 7),
so CG04's escape radroaches, MQ05's Enclave waves, Nellis's ants and others
never came (fo4_plugin_layout.md#dlc-script-bases). (2) Names starting with a
digit were never matched: about 25 properties, VMS07's three fiends among them.

(3) Consumables lost their script: CG02Sweetroll, VMS18DruggedWine,
NVDLC04RoughinItBedrollKit (fo4_pipeline.md#consumable-scripts). (4)
`IsPlaying` / `GetOwningQuest`: 28 errors, all Mabel Henderson's package chat;
a scene's script object is dead between two scenes of a chat, and the fallback
called it. The fallback is gone; `CurrentScene` reads again for up to 0.5 s.
(5) 53,037 lines were Galaxy News Radio's Playlist property, read before its
quest started. (6) `PlaceAtMe` of a sound returned None
(fo4_pipeline.md#placed-sounds).

Left: the shock trap and DLC04TheBrainNPC lines (harmless), and the Zeta
teleporter door's "no animation controller manager" (unexplained). The Mirelurk
`Kill()` errors did not come in these runs; the other older items were not
checked again.

Before that: F3NV_TraceScene: fixed 2026-12-09 and built; the round of
2026-12-13 still had 17 up to the end of `fo3_pitt` (14 `GetOwningQuest`, 3
`IsPlaying`; one `fo3_story` run alone had 22 before), all in `PlayingQuest`
called by `InConversation`: a scene `PlayingOwner` does not know falls through
to the two native calls. In the two `fo3_pitt` errors the trace shows a scene's
Begin in the same second, just before the error. Why the state did not answer
is not traced. `fo3_zeta` adds 3 more. Also in `fo3_zeta`:
`FALLOUT3_DLC05shockVolumeSCRIPT.OnTimer` stops its shader on None (112 lines
at DLC05FF01 stage 100, 40 in an earlier run).

The source does the same: its GameMode runs `actronaut.sms` every frame before
anyone has stepped in. Harmless, log noise only; a None check on a converted
`sms`/`pms` would silence it. The `IsBoundGameObjectAvailable` check did not
hold: the scene's script object unbinds as the scene ends while the calls run
(fo3_story 2026-12-09: 20 IsPlaying and 2 GetOwningQuest errors, all at
`InConversation`'s line after the check, in a build that had it). Now nothing
is called on a converted dialogue scene: its begin and end fragments record
whether it plays and its quest, and `TES4Polyfill.PlayingQuest` reads those for
`CurrentScene`, `NpcChat`, `InConversation`, `Talking` and
`EndChatOnNewPackage` ([unbound
scene](../commentary/script_convert.md#unbound-current-scene)).

Needs the script stage for both games

**Mechanism and levers:** Lead for the Point Lookout spam:
`DLC04Mirelurk1REF`–`6REF` are Fallout3.esm creatures (0003E492…, no EditorID,
not persistent) that PointLookout.esm overrides to name them and flag them
persistent; the script kills them every 5 s, so an override our DLC build does
not carry leaves the properties None. Check the built Point Lookout plugin for
those overrides (a [master-blindness](../../CLAUDE.md#master-blindness) case if
missing). The rest still need their source lines read. FNV runs 2026-12-07/08:
FO4's own Nuka-World `DLC04MQ00Radio` (06007D20, DLCNukaWorld.esm) errors every
game hour, 35 lines in one 16-min run: `DLC04MQ00RadioScene.IsPlaying()`,
`DLC04MQ00.GetStageDone(520)` and `.Start()` on None
(`references/fo4_scripts/Base/DLC04/DLC04MQ00RadioScript.psc` line 20).

Both properties are DLCNukaWorld.esm's own scene and quest, so something in the
FNV profile's load order removes or replaces them while the radio quest keeps
running; not yet traced

### <a id="d28"></a>D28: Walking speed, falls and melee damage

**Issue:** [#29](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/29)

**Case:** data and code (the mechanics session's player stats page);
`zz_mechanics/03_carry_weight` (200 at Strength 5; not run yet)

**What differs:** The player carries 50 more: FO4's base is 200 + 10 per
Strength, FNV and FO3 150 (nothing of ours writes fAVDCarryWeightBase). FNV's
speed penalties are gone (heavy and power armor −15 %, medium −7.5 %, big guns
−10 %, sneaking × 0.57; FO4 slows a sneaking run to 0.55 but a sneaking walk
only to 0.97); FO4 slows by equipped weapon weight instead, up to −40 %, never
by armor (read in Fallout4.exe). Short falls hurt more (217 against 157 at 200
units past 600) and the jump is 90 high against 64. Endurance gives no poison
resistance (FNV (END − 1) × 5).

Melee damage from Strength is FO4's × (1 + 0.1 × STR) (read in Fallout4.exe),
not FNV's flat STR ÷ 2 (a 10-damage knife at STR 6: FNV 13, FO4 16). AP
regeneration matches FNV's 6 % of max a second (HumanRace's 6.0; an earlier "~4
%" reading was wrong), but Agility gives more AP and regeneration is 25 %
slower in combat

**Evidence:** player stats page (same branch)

**Area:** carry weight, speed, falls, resistances, melee

**Status on 2026-12-13:** **Partly confirmed in game 2026-12-13:** carry weight
is 200 at Strength 5, poison resistance 20 at Endurance 5 (both games), and FO3
runs on fMoveWeightMax 150 and the 0.6 floor. Not measured: walking speed,
falls, melee damage.

Built: melee + STR × 0.5 flat on melee and thrown weapons (fAVDMeleeDamageMult
0), poison resistance (END − 1) × 5 (ability `FNV_DerivedStats`), and FNV speed
for the player: heavy −15 %, medium −7.5 % body armor, drawn two-handed guns
−10 %, holstered ×1.1, FO4 weight slowdown off ([derived
stats](fo4_combat_feel.md#derived-stats)); checked against the FNV decompile
(power armor has no term of its own, its Heavy or Medium flag decides). FO3's
rule is read and differs (Fallout3.exe 0x6017a0): equipped weight (worn items
and the weapon, no ammo, capped 150) × 0.4 ÷ 150 drawn, × 0.3 ÷ 150 and × 1.1
holstered, sneak × 0.57, no armor class or weapon type; not built, FO4's
weapon-weight slowdown runs instead
([speed](../reference/fallout_player_stats.md#speed-ours)).

FO3 rule built, its speed not measured: equipped weight for every actor (armor
enchantments; FO4's weapon rule at fMoveWeightMax 150; a holstered weapon by
weight-digit keywords; the player's holstered ×1.1), checked against
Fallout3.exe 0x6017a0 and Fallout4.exe 0x6cdbd0/0xbb28d0.

Open: sneak ×0.57, FNV NPC speed, the NPC holstered ×1.1

**Mechanism and levers:** Levers: the speed penalties and poison resistance
need perks or abilities

### <a id="d29"></a>D29: Ammo and perk damage apply after DT

**Issue:** [#30](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/30)

**Case:** `zz_nv_arena/06_dt_order`, not run yet: 10mm Round and Hollow Point
into Leather Armor (DT 6), 16 and 7 expected (the old order 20.5), crits
pinned and the torso aimed at ([damage cases](fo4_story_tests.md#damage-cases)).
The block's DT is not measured

**What differs:** Ammo damage effects and damage perks apply before DT in ours,
after it in FNV, so hollow points and +damage perks gain against armor: 20
damage ×1.5 against DT 15 is 7.5 in FNV, 15 in ours. Blocking adds no DT (FNV
adds 5 + 0.3 × Melee or Unarmed). FNV's weapon resistance-type step after the
damage floor is not modelled

**Evidence:** damage page (same branch)

**Area:** damage against armor, blocking

**Status on 2026-12-13:** fixed in code 2026-12-09, built 2026-12-13, not
played: FalloutDamage multiplies physical DT by the attacker's Mod Ricochet
Damage factor (entry 45) and divides the floor by it, which is FNV's order (DT,
then ammo and perk multipliers, floor 0.2 × hit). FNV's damage perks are copied
onto entry 45 (40 effects on 26 perks), and damage rounds sit on their ammo
mod's keyword (`armor_step`). A block adds fBlockSkillBase + fBlockSkillMult ×
Melee or Unarmed when FO4's own block test passes, and FO4's blocked share
(entry 39) is 0 ([after threshold](fo4_pipeline.md#after-threshold)).

FO3: no DT, unchanged. F3NV.dll is rebuilt (14 installed).

Open: FNV's resistance-type step and multi-round case; FO3's flat block share

**Mechanism and levers:** Lever: apply the ammo and perk multipliers in
`FalloutDamage` after DT; blocking DT needs its own effect. Two docs were wrong
and are fixed: the perks run in the armor step (0x9B5A30), and FNV's ranged
sneak multiplier is 2 ([sneak attacks](fo4_pipeline.md#sneak-attacks))

### <a id="d30"></a>D30: Karma and reputation messages

**Issue:** [#31](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/31)

**Case:** code (the mechanics session's karma and reputation page, read against
our scripts). Story cases (not yet run): `zz_fo3_society/01_karma` and
`zz_nv_society/01_karma_reputation`: RewardKarma stops at ±1000 in both games;
AddReputation takes only 1–5 (3 bumps 4), caps at the maximum, SetReputation
stores past it (Goodsprings, maximum 15). The HUD lines and sounds are not
checked: no step reads them

**What differs:** Karma changes are silent: no "You've gained Karma!" line,
icon or sound. `TES4Polyfill.ModKarma` has no clamp, so RewardKarma can push
karma past ±1000. SetReputation shows HUD lines FNV never shows (81 result
lines). AddReputation outside 1–5 should do nothing, Add should cap at the
maximum, and the reputation percent should be 0–1

**Evidence:** karma and reputation page (same branch)

**Area:** karma, reputation

**Status on 2026-12-13:** fixed and built (checked 2026-12-08: `FNV_Standings`
holds the sounds, texts and ±1000; RewardKarma goes through it in 152 FO3 and
126 FNV scripts, compiled from the current source): karma changes from kills,
theft and RewardKarma show FNV's gained/lost text and play UIKarmaUp/Down,
RewardKarma clamped to ±1000 ([karma
messages](fo4_pipeline.md#karma-messages)); SetReputation stores silently and
raw, Add/Remove take only 1–5, Add caps at the maximum, the percent is 0–1
([reputation messages](fo4_pipeline.md#reputation-messages)).

Open: the karma icon (FO4 notifications have none), ModAV/SetAV Karma (FNV's
routing not read), the two Lonesome Road GetReputationPct conditions

**Mechanism and levers:** `--import-only` (FO3, FNV and their DLCs: the
standings quest's new properties), `--scripts-only` (every plugin with
RewardKarma, and every masterless plugin for the static scripts)

### <a id="d31"></a>D31: Speech challenges and dialogue tags

**Issue:** [#32](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/32)

**Case:** data and code (the mechanics session's dialogue checks page)

**What differs:** FO3 Speech challenges always succeed in the FO4 build: 249
rolls, and 187 failure lines are never used. Perk and KNAM tags are lost (the
export drops INFO KNAM, so tags come from conditions). A tag's number is the
condition's raw value, but `skill_tags.NEEDED` adds 1 for `>` / `<=`. FO3
should show `[Science]` with no number and `[Speech, N%]` on challenges.
Challenge XP (5/10/20/30/50) and the Speech Successes / Failures counts are not
modelled

**Evidence:** [dialogue checks
page](../reference/fallout_dialogue_checks.md#ours)

**Area:** Speech checks, dialogue tags

**Status on 2026-12-13:** fixed: `zz_mechanics/07_speech_challenge` passed
(2026-12-09): Jericho's Easy challenge wins at Speech 100 with 10 XP and says a
failure line with no XP at Speech 0 ([speech
challenges](fo4_pipeline.md#speech-challenges)). FO3 challenges roll FO3's
chance (the Skyrim path's thresholds and reroll) and fail into copies of their
failure lines (249 challenges, 1,580 copies); INFO KNAM exported, tags from it
per line with the raw number, FO3's unnumbered; won challenges give their XP.
Read in Fallout3.exe (2026-12-09, [after the
roll](../reference/fallout_dialogue_checks.md#after-the-roll)): the chance is
(1 + 2 × (Speech − 50)/100) × (1 + (disposition − 30)/100) × (100 −
difficulty)/100, 100 above 0.9 (0x601ef0), with the speaker's live disposition
(factor 0.7–1.7; ours takes 1); each loss lowers that NPC's disposition by 5 +
20 × (1 − chance/100), a lasting modifier
([penalty](../reference/fallout_dialogue_checks.md#failure-penalty)); FO3 gives
the XP and counts Speech Successes when the option is chosen (0x922c50), counts
no Speech Failures (ours does, FNV's rule), and puts `[SUCCESS]` / `[FAILED]`
before the answer.

Penalty fixed in code 2026-12-09, built 2026-12-13, not played: saying a
failure copy lowers the speaker's disposition by int(5 + 20 × (1 −
chance/100)), the chance from Speech and the live disposition
(`F3NV_FalloutStandings.SpeechChallengeLost`).

Fixed in code 2026-12-29, not played
([#499](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/499)): the disposition
term in the roll, Say Once a Day leaving for the day, the prefix and the live
`, N%` tag ([speech challenges](fo4_pipeline.md#speech-challenges)). Routing
after a loss: [D86](#d86).

2026-12-12: its failures in the fo3_mechanics runs `2026-12-09_200138`,
`2026-12-10_183103` and `2026-12-11_071438` don't count: `water_rads` had left
AI detection off until `skill_book` in all three
([detection](fo4_story_tests.md#detection)).

**The rerun passed (2026-12-13,
`temp/test_queue/2026-12-13_033757/fo3_mechanics`):** 10 XP and the success
line at Speech 100, a failure line and no XP at Speech 0. The disposition
penalty is not checked

**Mechanism and levers:** `--export-only`, then the FO4 build (FO3, FNV and
their DLCs); the new static script `F3NV_SpeechCheck` ships with the masterless
builds

### <a id="d32"></a>D32: Death items, and which guns use up NPC ammo

**Issue:** [#33](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/33)

**Case:** data and code (the mechanics session's NPC inventory page). In
game, not run yet: death items in `zz_fo3_arena/02_saloon` (Gob's key) and
`zz_nv_arena/03_death_item` (Anderson's note); ammo in
`zz_fo3_arena/03_npc_ammo` (Lucas's 10mm, no NPCs Use Ammo: 300 rounds stay
300) and `zz_nv_arena/04_companion_kill` (Boone's Non-Playable rifle: 12
rounds stay 12)

**What differs:** NPC death items are missing: 658 FNV and 537 FO3 NPCs carry
INAM, and only the creature writer (`creatures._death_item`) writes one. The
NPCs Use Ammo flag is the FO4 stand-in's, not the original's. Companions use up
the ammo for a gun the player gives them, as in FNV (an earlier "infinite ammo"
reading was wrong, re-read in Fallout4.exe)

**Evidence:** NPC inventory page (same branch)

**Area:** loot, NPC ammo

**Status on 2026-12-13:** fixed and built ([death
items](fo4_pipeline.md#death-items); plugin checked 2026-12-08: FNV 349 NPCs
and 259 creatures, FO3 504 of 512 NPCs (the other 8 have empty source lists)
and 66 creatures; Use Ammo on 38 FNV weapons, not 39, and 13 FO3): every NPC
and creature gets FNV's death item (`npcs.with_death_item`; creatures before
only where the stand-in had an INAM); NPCs Use Ammo from FNV's Flags2 (39 FNV,
13 FO3 weapons)

**Mechanism and levers:** `--import-only`

### <a id="d33"></a>D33: Leveled spawns: level modifiers and encounter zones

**Issue:** [#34](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/34)

**Case:** data and code (the mechanics session's leveled lists page)

**What differs:** Cells respawn after 168 h, FNV 72 h (refines D19's 7 days
against 3). The ±1 level jitter on leveled picks is gone. The export drops LVLG
(global chance none, 18 lists), placed actors' level modifier (XLCM) and
encounter zone (XEZN), so none of them convert; FNV's level-modifier
multipliers also differ (0.5 / 0.75 / 1.25 / 2). Flags, pick rules, zone level
and lock already match

**Evidence:** leveled lists page (same branch)

**Area:** respawn, leveled spawns

**Status on 2026-12-13:** respawn and jitter fixed and built 2026-12-09
(unchanged). LVLG, XLCM and XEZN in code 2026-12-09, built 2026-12-13, not
played (the fields are in the built plugins: Fallout3.esm 28 LVLG and 2,845
XLCM, FalloutNV.esm 23 and 290; built from a fresh export of FalloutNV,
Fallout3, BrokenSteel, Anchorage, ThePitt, PointLookout, Zeta, DeadMoney,
HonestHearts, LonesomeRoad). The export dumps LVLG.Global (LVLI/LVLN/LVLC),
XEZN and XLCM (ACHR/ACRE/REFR/PGRE) and WRLD XEZN. The import writes LVLI/LVLN
LVLG on the converted global, ACHR XEZN on the converted zone (encounter zones
were already converted, masters' zones included) and XLCM with the source's
tier copied (both exes index four tiers 0–3 and take floor(level × mult), at
least 1: Fallout3.exe 0x5e9c10/0x72a780, Fallout4.exe 0x2a7ea0/0x5d62e0).

FO4's fLeveledActorMultEasy/Medium/Hard/VeryHard carry the source's
0.5/0.75/1.25/2.0 (Boss), so tiers match exactly ([level
modifier](../reference/fallout_leveled_lists.md#level-modifier)). Measured: FNV
XLCM 297, ref XEZN 16, LVLG 37; FO3 XLCM 2,856, ref XEZN 381, LVLG 30, WRLD
XEZN 19. Case `zz_mechanics/12_settings` checks the mults. FO3's 222 marker
REFRs with XLCM are exported, not converted

**Mechanism and levers:** Levers: iHoursToRespawnCell 72 (and Cleared) and
iCalcLevelAdjustUp / Down 1 are one setting each; LVLG, XLCM and XEZN need the
export first

### <a id="d34"></a>D34: A sniffer who sees through a disguise raises the alarm

**Issue:** [#35](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/35)

**Case:** `zz_nv_society/02_disguise`: NCR Trooper Fatigues in the
NCR Embassy start the pulse, which touches an MP (a sniffer); the MP set on the
player must turn NCRFactionNV hostile and bring another MP into the fight.
Laptop runs since 2026-12-15:
- The `pulse_probe` casts never ran. FO4's console `cast <spell> <target>
  <source>` refused each one with "Missing parameter Source", so that first run
  says nothing about the pulse. The probes now pass `Instant`, the source
  Papyrus `Spell.Cast` uses.
- `startcombat` does not take on this MP (116839): IsInCombat stayed 0 for 10 s
  in all 4 runs, while Sunny Smiles (104E85) fights at once in `04_chatter`.
  That is authored and converts faithfully. The outfit script
  (NCRFactionOutfitWarningScript) runs `setally PlayerFaction
  ArmorNCRFactionNV 1 1` on equip (ours: `PlayerFaction.SetAlly(
  ArmorNCRFactionNV, true, true)`) and adds the player to
  ArmorNCRFactionNVEnemy (134B47); the player never joins ArmorNCRFactionNV
  (134B6C). The MP is in 134B6C, so `GetFactionRelation player` reads 3
  (friend). Only the pulse frees him: its effect script takes a touched
  VNCRSnifferFaction (12676F) member out of 134B6C and adds him back when the
  effect ends; combat then fires the sniffer's `SendAssaultAlarm` (FNV's
  OnStartCombat Player, our OnCombatStateChanged).
- **The open defect: the pulse does not reach the MP.**
  DisguiseFactionPulseActorEffect (1413D1, Touch, area 25) is cast by quest
  1411A8 every second, yet MP 116839 never read IsSpellTarget 1, while sniffer 8CB33D (the converted
  ref of FNV ACHR 11683F, in 12676F) right beside the player read 1 when the
  player cast it. The case now checks that 116839 leaves 134B6C before
  `startcombat`, and reads 8CB33D's target state, membership and distance.
  `GetAV Aggression` and `GetAV Confidence` are not console actor values in
  FO4 ("Item 'Aggression' not found"), so those reads are gone
- Case `touch_vs_self` asks whether, in FO4, a player-cast Touch spell with an
  area misses a nearby NPC that a Self spell with an area reaches (the pulse
  and BloodyMessNearbySpell against crYaoGuaiRoarFearSpell and
  DetectLifeSpell), before CIOS casts are written as Self. FNV casts the pulse
  the same way: its quest script runs `Player.CIOS`, and its
  DisguiseFactionPulseCasterREF `MoveTo`/`Cast` lines are commented out.
  Measured: Self + area spells reached the MP, Touch + area spells never did.
  CIOS casts as Self ([cast on self](fo4_pipeline.md#cast-on-self)): fix in
  PR #210, awaiting a build

**What differs:** FNV disguises are content, not engine, and all of it converts
(armor scripts, the pulse quest, `setally`). One gap: a sniffer's
`SendAssaultAlarm Player NCRFactionNV` becomes `sniffer.SendAssaultAlarm()`,
the sniffer as victim, so its crime faction raises the alarm, and our NPCs have
none (D2): only the sniffer fights. Not played

**Evidence:** disguise page (same branch)

**Area:** disguises: a sniffer seeing through one

**Status on 2026-12-13:** Fixed in code 2026-12-09, built 2026-12-13, not
played: `SendAssaultAlarm` picks the victim as FNV does (the caller; a named
non-player victim, faction ignored; with `Player` and a faction, a detecting
member, caller first, else no one); the victim raises the alarm and its Track
Crime factions turn hostile by the assault rule; the named faction is never set
directly ([crime-faction](fo4_pipeline.md#crime-faction))

**Mechanism and levers:** Lever: raise the alarm for FNV's faction (e.g. its
members near the player start combat), or the CRIF fix from D2

### <a id="d35"></a>D35: Water gives too few rads

**Issue:** [#36](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/36)

**Case:** `zz_mechanics/05_water_rads`: 10 s in Megaton's bomb pool, about 2
rads a second. Run 2026-12-07: 0 rads after 10 s. The build is right
(FNV_MegatonBombWaterOpen's contact spell FNV_WaterHeal5TerribleContact is 2.00
a second, FNV_WaterTypeMegatonWater's 0.60), so either the player stood above
the water or FO4 dropped the dose. The retry showed the player at z 11713,
above the surface: the pool is MegatonPlaza's cell water (XCLW 11674), not a
placed water ref, and the case stood on land beside the bomb. The case now
stands on the pool floor (LAND about 11648 at x -2560, y -26176) and checks z <
11674 first.

Run water 2026-12-07: passed: below the surface, and 8–40 rads after 10 s, so
the build's dose is right

**What differs:** Water rads are 10× FNV's: FNV scales the water spell by 0.1
while wading or swimming; FO4 keeps the spell on the player in water and
applies its value every second (read in Fallout4.exe), and
`water_spells.contact` writes it whole, so Bad water gives 10 rads a second
against 1. Breath is 35 s flat against FNV's 10.5–15 s by Endurance (12.5 at
END 5). FNV creature swim flags are dropped on rig races (190 FNV swimmers).
FNV holsters weapons in deep water; FO4's water code never sheathes (the swim
graph's action unread).

FO4 NPCs never drown (they get a Surface package) while FNV's non-swimmers do,
and FO4 shows no breath meter

**Evidence:** water page (same branch)

**Area:** water: rads, breath, swimmers

**Status on 2026-12-13:** **Rads look too low (round 2, 2026-12-13):** with the
save's rads cleared first, 10 s in Megaton's pool gave 2.56, not about 20. The
case checks the player is under the surface on arrival, not for the whole 10 s,
so a drift out of the water is not ruled out; the 2026-12-07 pass may have
counted the save's 9.14.

Before that: rads fixed and built (the 2026-12-13 run could not tell: the save
carried 9.14 rads, so "no rads on arrival" failed and the later checks passed
falsely; the case now clears them first, not rerun); breath fixed and built
2026-12-09 (`zz_mechanics/12_settings` read the values in game,
`temp/test_queue/2026-12-09_032433`): fActorSwimBreathTime 10 (FO3/FNV
fActorSwimBreathBase) plus Endurance × 0.5 on the combat rules perk's Mod
Breath Timer entry (Fallout4.exe 0x6ce81b), 10.5–15 s
([breath](fo4_combat_feel.md#breath)); rig races now take the source creatures'
swim flags ([D49](#d49)).

Holstering in deep water and NPC drowning open

**Mechanism and levers:** Levers: one breath GMST for the average, a perk entry
for the Endurance term; RACE Swims 0x40 / No Combat In Water 0x800

### <a id="d36"></a>D36: Healing by skill, and Hardcore sleep

**Issue:** [#37](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/37)

**Case:** none yet (stimpak and food at Medicine / Survival 100 against 0)

**What differs:** Stimpaks don't scale with Medicine (FNV × (1 + 2 × Medicine ÷
100), × 3 at 100); food and drink don't scale with Survival (× 3 at 100),
Hardcore needs included; FO3's food heals unscaled (Fallout3.exe), so FO3 food
already matches. Hardcore sleep heals full Health in ours, FNV only outside
Hardcore. Natural regeneration matches in effect

**Evidence:** healing page (same branch)

**Area:** healing: skills, Hardcore sleep

**Status on 2026-12-13:** **Better Healing passes too (round 2, 2026-12-13):**
about 108 from a stimpak at Medicine 100 and 180 from food at Survival 100.

**Passes in game (2026-12-13, `13_healing` and New Vegas's `04_healing`):** a
stimpak heals about 30 at Medicine 0 and 90 at 100; New Vegas food about 50 at
Survival 0 and 150 at 100, its rads unscaled; `Player.SetAV Health 1` leaves 1.

Not checked: Better Healing, Hardcore sleep. Built in f3nv-0.27: stimpaks scale
with Medicine, FNV food and drink with Survival ([healing
skills](fo4_combat_feel.md#healing-skills)); the food rads exclusion moved to
tab 1 ([food rads](fo4_combat_feel.md#food-rads)). Since then: a script's base
Health write or read on the player takes off or adds the player rules' +20
(`script_convert/player_health_fallout4.py`, global TES4PlayerHealthGap), so
MQ09's `Player.SetAV Health 1` leaves 1 ([set
health](fo4_combat_feel.md#set-health)); FNV Better Healing's ×1.2 on items'
Health effects ([better healing](fo4_combat_feel.md#better-healing)).

Cases `zz_mechanics/13_healing`, `zz_nv_mechanics/04_healing`; sleep to its end
mends in full outside Hardcore
([sleep](../reference/fallout_sleep_wait_travel.md#sleep-heal))

**Mechanism and levers:** Levers: player perks on FO4 entry 6 (Modify Recovered
Health), × (1 + skill × 0.02), as `spike/weapon_skills.py` builds entry 35
(whether entry 6 also touches food is not known); cache Health with the limbs
in `F3NV_Hardcore.OnPlayerSleepStop` (a static script: rebuilds
`--scripts-only` for every masterless plugin)

### <a id="d37"></a>D37: Fleeing and allies joining

**Issue:** [#38](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/38)

**Case:** fights (D7–D9 cases): who takes cover, who flees, who joins. The
`01_settings` cases of `zz_fo3_arena` and `zz_nv_arena` read fConfidenceAverage
0.1875 and fCombatThreatRatioUpdateTime 7.5; not run yet. Fleeing itself has no
case: it turns on the fight's strength ratio, which no step reads

**What differs:** 6 FNV combat styles with partial cover chances (10, 50, 65 %)
take cover every time in ours. Fleeing works like FNV's on FO4's thresholds:
FO4 reads fConfidence\* through a pointer table and flees when the tier's value
beats a combat-strength value (0xed96d0; Cowardly always, Foolhardy never);
Fallout4.esm's Average is 0.15 against FNV's 0.1875, so Average NPCs flee a
little later (an earlier "never read" came from an xref tool that misses
pointer-table reads). FO4 allies join from up to 8192 units against the
attacker, FNV only what each detects: expect larger fights.

FNV's flee distances (ally 1000–3000) and 30 s wait are not written; FO4's
1536–4096 apply

**Evidence:** morale page (same branch)

**Area:** combat: cover, fleeing, allies joining

**Status on 2026-12-13:** Fixed in code 2026-12-09, built 2026-12-13, not
played: the fConfidence* tier values, the modifier range and
fCombatThreatRatioUpdateTime 7.5 are carried; F3NV.dll 6 (`flee.cpp`) makes the
Flee Link use FNV's threshold T(tier) - m and steps a fleeing actor a tier up
when hit or when its target is within fCombatFleeBoostConfidenceTargetRadius
([flee-rule](fo4_combat_feel.md#flee-rule))

**Mechanism and levers:** No record lever for cover: FO4 has no cover chance,
CSCV only sets how far an NPC searches for cover (0 turns it off), so FNV's
partial chances can't be written (an earlier "scale CSCV" lever was wrong)

### <a id="d38"></a>D38: Repair cap and crafted-item counts

**Issue:** [#39](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/39)

**Case:** `zz_fo3_society/03_workbench` (not yet run): Craterside Supply's
workbench, a Dart Gun without its gland, must show all four counts in its
failure message (the new `box` step), then make one gun from one of each part.
Not checked: the repair cap (a wiki source only) and the Weapons Created stat
(no step reads a misc stat)

**What differs:** `ShowMessage` keeps two numbers: messages with three or more
`%` slots (13 SCPT calls, e.g. FO3's workbench "you need X, Y, Z and N caps")
show 0 for the rest. FO3 caps player repair at 40 % + 0.6 % per Repair point
(one source, not confirmed); ours repairs to 100 %. Items Crafted / Weapons
Created stats are not counted (no XP rides on them). Doc fix:
`fo4_plan_closing_drift.md` says FO3's workbench plays in FO4's cooking menu;
it stays FO3's scripted message menu

**Evidence:** crafting page (same branch)

**Area:** crafting and repair

**Status on 2026-12-13:** numbers fixed and built (checked 2026-12-08: messages
take nine numbers in every plugin; calls passing 3 or more in 60 FO3 and 134
FNV scripts, compiled from the current source): every ShowMessage number
reaches the message, up to nine, plain or button menu (21 calls pass four;
[ShowMessage numbers](../commentary/script_convert.md#showmessage-numbers));
the closing-drift doc already says FO3's workbench stays its scripted menu.

2026-12-31 ([#500](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/500)): FO3's
[repair cap](fo4_condition.md#repair-cap) is built, not played. Weapons Created
stays out: Fallout 4 has no such stat.

**Mechanism and levers:** `--scripts-only` (FO3, FNV and their DLCs)

### <a id="d39"></a>D39: Perk entry points

**Issue:** [#40](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/40)

**Case:** none yet (take Cannibal or Contract Killer and use it)

**What differs:** Perk entry points dropped: Activate (27: Cannibal, Mister
Sandman, Robotics Expert, Ghastly Scavenger, 10 perks offer nothing;
`TES4Polyfill.StartCannibal` exists but no perk calls it); Add Leveled List On
Death (21: Contract Killer and Lawbringer ears and fingers never drop);
Educated (10, +2 skill points a level); also 52 (Super Slam, Dead Money
knockdowns), 46 (Meltdown), 28 (Mysterious Stranger), 55 (Pack Rat), 53, 26,
17, 22, 73 and the companion detection perks (69–71). Doc fix:
`fo4_perks.md#census` calls 27, 28, 46, 52, 55 and 10 mapped; none is in
`perks.py` (corrected)

**Evidence:** perk entry points page (same branch)

**Area:** perks

**Status on 2026-12-13:** partly fixed: Educated passed in
`zz_mechanics/08_perks` (15 points a level, 18 with it: FO3's +3). Contract
Killer and Lawbringer fixed: both passed in `08_perks` (2026-12-09,
`temp/test_queue/2026-12-09_032433`: the good settler drops an Ear, Mister
Burke a Finger): converted NPCs and creatures carry
`FNV_Alignment{VeryEvil,Evil,Good,VeryGood}` keywords from their resolved karma
(templates and all-agreeing leveled lists followed), and GetIsAlignment becomes
HasKeyword; on the player or a line's target it is the karma global by the
fAlign bands ([alignment](fo4_perks.md#alignment)). 9 conditions in 7 records
(FO3: 2 perks, 2 INFOs; FNV: 3 Lanius INFOs); keywords on up to 1,441 FO3 and
1,540 FNV actors.

Cases `08_perks` `contract_killer` and the new `lawbringer` (Mister Burke).
Activate perks 27 → 14 with a `PK_` fragment, 21 → 9, 17 → 8, 10 →
`SkillPointsBonus`, 22 → a CarryWeight ability
([activate](fo4_perks.md#activate)).

Left open: 28, 46, 52, 55, 73, 53, 26, 69–71, Logan's Loophole (10 Set Value)

**Mechanism and levers:** 28: script AddPerk of Fallout4.esm's
MysteriousStranger01; 46/52: a designed spell and chance on entry 51; 55/73:
verify FO4 entries 31/32

### <a id="d40"></a>D40: Guns keep full damage at range

**Issue:** [#41](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/41)

**Case:** `zz_nv_arena/05_damage_at_range` and `zz_fo3_arena/05_damage_at_range`,
not run yet: one Hunting Rifle hit from 2, 10 and 60 m (`shoot … from <units>`),
the same loss expected at each; the built rifle's range is 256 units, so 10 and
60 m are past it ([damage cases](fo4_story_tests.md#damage-cases))

**What differs:** Guns lose damage with distance in ours; FNV's never did.
Every converted gun keeps an FO4 Out-of-Range mult (0.5, shotguns 0.1), so
creature guns fall off past FNV's AI range (often 768–2000). Also: Range Fixed
(flamers, no V.A.T.S. shot past Max) not carried; travelling shots on beam
stand-ins (Incinerator) fly at the stand-in's speed without FNV's gravity;
FO4's ricochet and V.A.T.S. penetration perks act on our guns, FNV had neither.
Whether FO4's combat AI reads weapon range (fCombat\*OptimalRange) is not
checked

**Evidence:** weapon range page (same branch)

**Area:** guns: range and projectiles

**Status on 2026-12-13:** falloff fixed and built (plugin checked 2026-12-08:
120 FNV and 71 FO3 guns at 1.0): every gun copy's Out-of-Range mult is 1.0, and
the copied laser splitters and plasma flamer barrels drop their own ([no
falloff](fo4_pipeline.md#no-falloff)).

Open: Range Fixed, beam stand-ins' speed and gravity, FO4's ricochet and
V.A.T.S. penetration perks, whether FO4's AI reads weapon range

**Mechanism and levers:** `--import-only` (FO3, FNV and their DLCs)

### <a id="d41"></a>D41: Map markers, quest targets and the compass

**Issue:** [#42](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/42)

**Case:** none yet (a quest's ShowMap, then try to fast travel there)

**What differs:** `ShowMap` makes a marker a fast-travel target at once in
ours; FNV only shows it. QSTA "Compass Marker Ignores Locks" is dropped on 105
FNV quest targets (same bit in FO4). Discovery gives 20 XP against 10 (see
[settings](#settings)). Compass enemy ticks reach 2856 by Perception and don't
shrink while sneaking (FNV 3000 / 1500)

**Evidence:** map markers page (same branch)

**Area:** map markers, quest targets, compass

**Status on 2026-12-13:** ShowMap and QSTA fixed and built; discovery XP fixed
and built 2026-12-09 (`zz_mechanics/12_settings` read the values in game,
`temp/test_queue/2026-12-09_032433`): iXPRewardDiscoverMapMarker 10 (FO3/FNV
ESMs; Fallout4.esm 20) ([carried
settings](fo4_combat_feel.md#carried-settings)).

Open: the compass enemy range by Perception and sneak

**Mechanism and levers:** `--import-only` (FO3, FNV and their DLCs: QSTA
flags), `--scripts-only` (every plugin with ShowMap, Oblivion.esm included,
since the row is shared)

### <a id="d42"></a>D42: Radio stations fade at the edge of their range

**Issue:** [#43](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/43)

**Case:** `zz_fo3_world/00_radio`, `zz_nv_world/00_radio` (not run yet): reach
only, by `IsPlayerListening` inside and past a station's radius (Galaxy News,
Black Mountain) and Ashur's broadcast outside The Pitt. The fade itself has no
case: no step reads signal strength

**What differs:** Ten station references play at the weakest signal (5 %)
everywhere in range and cut off hard at the edge: FO4's signal is (distance -
max) / (min - max), and ours wrote min = max, which no working vanilla
reference does. FO3: MS16Vault101ExternalRadio, MS18RadioSignal,
MQ04RadioBroadcast, RadioVault101 ×2, HD00HouseRadio ×2; FNV:
RepconRadioStation ×2, vCasinoUltraLuxeRadio. The Pitt's DLC01AshurSpeakers (a
Worldspace station) was heard in every world. Corrected: MuseumTech01Talker is
no fault (its base isn't flagged Radio Station, so it gets no transmitter); FO4
does follow doors for the signal (0xbe5c80, 0xbe26e0), and only a placed
radio's sound is straight-line

**Evidence:** radio page (same branch)

**Area:** radio: reach and fade

**Status on 2026-12-13:** cause found by another session, fixed on branch
`ThyMrMan/Found-Difs` (4126366c), merged into `fo4-testing` 2026-12-13, built
2026-12-13, not played

**Mechanism and levers:** `spike/radio.py`: a Radius station without static
fades over its last 10 % (fRadioStaticAtOuterRadiusPct, default 0.1 in both
exes), a local station stays clear to its edge (17,799 / 17,800), a Worldspace
station heeds distance. Needs Fallout3, FalloutNV and ThePitt rebuilt.

Open: an indoor-only station can be picked up just outside its door (no record
setting against it); whether FO4 finds a door route from The Pitt to another
world

**Run on 2026-12-16** (full build): Ashur's broadcast and the Vault 101 PA
passed; three checks failed.

- Galaxy News not heard 32,900 from `RadioGalaxyNewsRef01`. Cause: FO4 lists
  only a transmitter a running quest's alias holds, and the station quest's
  Host held `RadioGalaxyNewsRef02` (disabled until MQ02). PR #173 gave each
  reference of a station placed more than once its own alias
  ([transmitter aliases](fo4_radio.md#transmitter-aliases)). **Not fixed by
  it:** the rerun on the same save still failed (`IsPlayerListening 81`
  0.0 after 20 s), because a new alias is filled only at quest start, and
  GNR's playlist `Bind()` never ran on that save. A load-time revival
  (`F3NV_NewGame.ReviveStations`) followed; not yet played.
- Black Mountain still heard 100,600 away, 10 s after `cow`. No converter
  cause found: XRDO 47,500 / 50,000 at FNV's position, the only transmitter on
  80.5. Lead, not verified: a path search started during the teleport fails,
  and FO4 keeps the old reach for 5 s × 4 = 20 s
  ([signal](../reference/fallout_radio.md#fo4-signal)).
- The Ultra-Luxe lounge (8.5) not heard in its casino. Its transmitter is
  written as the passing Vault 101 PA's (17,799 / 17,800, Host of a
  start-enabled quest); only the frequency differs, below the Pip-Boy's band.
  No cause found in the picker; FNV's Pip-Boy does not list a Non-Pipboy
  station either, so the check may measure the wrong thing.

**Case changes after that run** (branch `tests/radio-stations`, not run yet):

- The check measures the right thing: FO4's picker has no band or Pip-Boy
  flag, and the Pip-Boy and the casino's speakers run the same pick and signal
  ([one picker](../reference/fallout_radio.md#fo4-picker)), so the Pip-Boy
  tuned to 8.5 in the casino hears what its speakers hear. A control now
  checks the lounge's program quest (`FNV_vUltraLuxeRadioQuest`) runs, since
  its Host alias is what lists the transmitter. The built FalloutNV.esm has
  the transmitter (8.5, 17,799 / 17,800, ULCasino, held by that quest) and its
  20 speakers on 8.5 (4 in ULCasino), off until `VintageRadioStartOnSCRIPT`
  turns them on as they load.
- Every "gone after a teleport" check (Galaxy News, Black Mountain, the Vault
  101 PA, the lounge) now waits 20 s, the hold after a failed path search
  (5 s × 4), then gives the reach 10 s more to drop.
- [#174](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/174): each DLC
  Everywhere station is heard on its own frequency (Anchorage 112.5, The Pitt
  113.5, Zeta 114.0; Dead Money 90.0, Honest Hearts 109.0, Old World Blues
  109.5, read back from the built plugins), and is silent there once its
  program quest stops, so no other station shares it.

**New-game run on 2026-12-16 17:07:** the lounge still read 0 in its casino,
but its speakers heard it: its program began 4.4 s after the casino loaded
(`F3NV_RadioPlaylist.Heard` true through a speaker, since the Pip-Boy check was
failing) and its first line lasted 4.1 s, not the 17 ms of an unheard station.
The check was the fault, but not as first thought. A stale off-band reach
after the teleport was blamed ([off the band](../reference/fallout_radio.md#fo4-off-band)),
and #188 moved the tuning inside the casino; the reordered case still failed.
The Black Mountain "gone" check before it had lost the tuned station, which
turns Fallout 4's Pip-Boy radio off
([signal lost](../reference/fallout_radio.md#fo4-signal-lost)), so the lounge
check listened with the radio off. #189 turns the radio on again after every
gone check; not yet confirmed by a run. No converter change.

### <a id="d43"></a>D43: Skill books

**Issue:** [#44](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/44)

**Case:** `zz_mechanics/11_skill_book`: Arlington Library's Science book gives
1 point. Run 2026-12-07: Science stayed 20, but E hit an empty crosshair
([D81](#d81)), so the book was never read; the case now activates it from the
console; reading in combat has no case

**What differs:** FO3 skill books give 3 points in ours, 1 in Fallout 3:
Fallout3.esm sets no `fBookPerkBonus` (checked in the export), so
`readables.py:61` falls back to 3.0. Reading in combat works in ours; FNV
and FO3 refuse and keep the book. No "Speech increased by 3" message, no Books Read
count. Doc note: `fo4_spikes.md` (HasPerk read as without the perk) is stale,
`fo4_pipeline.md` has the current rule

**Evidence:** skill books page (same branch)

**Area:** skill books

**Status on 2026-12-13:** points fixed and built, `skill_book` passed in game
on FO3 after its case fix (`export_index.setting`, falls back to 1.0: FO3's 16
skill books give 1, FNV's 17 keep 3; [pipeline](fo4_pipeline.md#skill-books)).
Combat refusal, message and Books Read count fixed in code 2026-12-14
(`F3NV_SkillBook`, not built or played; [ours](../reference/fallout_skill_books.md#ours))

**Mechanism and levers:** Lever: —

### <a id="d44"></a>D44: Scheduled people reach places in add-ons' cells

**Issue:** [#45](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/45)

**Case:** watch a scheduled NPC's day from another cell (e.g. Megaton's
residents between home and Moriarty's)

**What differs:** FNV puts an actor straight at its sleep or eat spot when it
picks that package offscreen; FO4 plans the path over the navmesh but moves
NPCs only while their cell is attached; in a detached cell nothing moves them
until a catch-up, which skips anyone sitting in furniture, and interior actors
are placed at their package location when the player enters (read in
Fallout4.exe). An exterior actor whose path fails stays where it was. FO4 does
plan paths for actors in unloaded cells over navmesh (read in Fallout4.exe), so
our cell-to-cell navmesh links matter offscreen; how such an actor then moves
along the path is unread.

In a scoped build, scheduled NPCs from unbuilt cells never arrive: they are not
placed, so a missing NPC there is not a package bug. FO4's exe defaults (now
readable: the session fixed `x64_xref.py --setting-search`): unloaded paths
on (bDisableUnloadedPaths 0), low-process budget 2 ms as FNV

**Evidence:** offscreen AI page (same branch)

**Area:** NPCs away from the player

**Status on 2026-12-13:** fixed in code on `ThyMrMan/Found-Difs` (57552122),
merged into `fo4-testing` 2026-12-13, built 2026-12-13, not played: add-ons
dropped every navmesh link leaving the cells they edit (Broken Steel 4,932);
they are kept now, and FNV's island outlines are written. Far-off NPCs do walk
the navmesh in FO4, as in FNV

**Mechanism and levers:** Suspect a broken cell-to-cell navmesh link when an
exterior NPC never arrives

### <a id="d45"></a>D45: Rounds per shot and weapon mods

**Issue:** [#46](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/46)

**Case:** none yet (fire a Gauss rifle or plasma gun, count rounds)

**What differs:** Ammo use per shot is dropped: Gauss, Tesla and pulse guns (5
a shot) and plasma (2) use one round in ours (17 FNV guns, 41 with DLC). Weapon
mods' max condition is ignored (15 slots across FNV and DLC), though our
condition system exists. NPCs never pick a round. Split beam's DT division,
regen and projectile-speed mods, and the bean bag's fatigue are not built. Ammo
damage before DT is D29. Doc note: `fo4_pipeline.md` and `ammo_mods.py` still
count ammo condition effects as having no FO4 counterpart

**Evidence:** ammo and mods page (same branch)

**Area:** ammo and weapon mods

**Status on 2026-12-13:** **Gauss Rifle passes in game (round 2, 2026-12-13):**
one shot takes 5 cells; a Hunting Rifle shot takes 1. partly fixed and built
(plugin checked 2026-12-08: 17 FNV guns and the MIRV; 4 OMOD keywords found
where 5 were expected, not followed up): rounds per shot ([ammo
use](fo4_condition.md#ammo-use): magazine in shots, the player script takes the
rest of each shot's rounds; 17 FNV guns, FO3's MIRV) and mods' max condition
([mod condition](fo4_condition.md#mod-condition), 15 mods); the doc and counter
note fixed. Open, with no FO4 lever found: NPCs picking a round, split beam's
DT division, regen and projectile-speed mods, the bean bag's fatigue

**Mechanism and levers:** `--import-only`, `--scripts-only`

### <a id="d46"></a>D46: Health of leveled creatures and people

**Issue:** [#47](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/47)

**Case:** gunfights (D7–D9 cases): how many hits a leveled creature or NPC
takes. In game, not run yet: `zz_fo3_arena/02_saloon` (Colin Moriarty, level
10: 70) and `zz_nv_arena/02_creature_health` (nightkin sniper, level 14: 140)

**What differs:** Leveled creatures are far too weak: 45 FNV and 10 FO3 PC
Level Mult creatures keep their level-1 health (nightkin sniper 10, FNV 140 or
more). Leveled NPCs are short too: 268 FNV and 197 FO3 records at level 1's
number (a paladin 160 against 230+). Their skills stay the CK's numbers, not
recomputed for the player's level

**Evidence:** NPC stats page (same branch)

**Area:** NPC and creature health by level

**Status on 2026-12-13:** health fixed and built, with gaps (plugin checked
2026-12-08: 210 FNV and 175 FO3 NPCs on the level-scaled class, but 7 FNV and
17 FO3 are on Fallout4.esm's Citizen class, which weights Health, and 8 FNV and
5 FO3 have both flags cleared, open; the creature ability on FNV 19 of 25 (6
templated) and FO3 10 of 10): PC Level Mult NPCs keep Auto-calc on a class
without a Health weight (FO4 adds 5 a level, as FNV; [NPC
health](fo4_pipeline.md#npc-health)), creatures carry a per-level Fortify
Health ability under GetLevel ([creature
stats](fo4_pipeline.md#creature-stats)). Skills by level fixed in code
2026-12-31, not built ([skills](fo4_pipeline.md#level-skills))

**Mechanism and levers:** Lever: skills by level (`npc_skills` level-term
ability)

### <a id="d47"></a>D47: Scripts pause during conversations

**Issue:** [#48](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/48)

**Case:** story runs: a stage, `MoveTo` or fight landing mid-conversation

**What differs:** Scripts keep running through conversations in ours; FNV
pauses GameMode during dialogue, and only 76 speaking scripts are held. The
opening quests (CG00 etc.) ran every frame in FNV, ours every 0.1 s. Slow
motion doesn't slow our script timers (real-time GetSecondsPassed).
Effect-script updates run every 0.5 s, not every frame

**Evidence:** script timing page (same branch)

**Area:** script timing

**Status on 2026-12-13:** Fixed in code 2026-12-09, built 2026-12-13, not
played: every poll the menu hold covers (quest, actor, object, effect) now
holds in dialogue on `TES4Polyfill.PlayerTalks()` (outside a talk one
stored-speaker read; `PlayerIsInDialogue` asked at most every 0.1 s through
`F3NV_State.StillTalking`); FNV 608 of 684 and FO3 446 of 531 polls newly held;
scripts whose MenuMode block polls hold only their GameMode bodies ([dialogue
hold](../reference/fallout_script_timing.md#dialogue-hold)). Played 2026-12-27:
in about 1 talk in 4 the hold ended between the talk's greeting and its choices.
Fixed in code, not yet played: `F3NV.dll` 21 sees the [change of
scene](../reference/fallout_script_timing.md#between-scenes), and a pass now asks
`TES4Polyfill.Busy()`, one DLL call for menu and talk.

Open: opening quests at 0.1 s, Turbo and the effect update rate.

**Mechanism and levers:** Suspect this first when a stage, `MoveTo` or fight
happens mid-dialogue in a run

### <a id="d48"></a>D48: Quests fail, hand over and restart

**Issue:** [#49](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/49)

**Case:** story runs: a quest that should fail or hand over to the next

**What differs:** Fail Quest is dropped: 126 FNV log entries (96 quests, e.g.
VCG02, VCG03, NellisSunshineBoogie) and 16 FO3 (12 quests, MQ02, MS01, MS03)
never fail their quest, so it stays active in the Pip-Boy. Next Quest is not
exported (`fo3fnv_export` skips QUST NAM0), so a follow-on quest never starts
that way (count not measured). A stopped quest started again forgot its stages
in ours; [now it keeps them](../reference/fallout_quests.md#started-again)
(#253, in code, not played).

FO4's Fail flag acts as FNV's except on an already-completed quest. Allow
Repeated Conversation Topics (94 FNV, 96 FO3 quests) has no FO4 flag
(unconfirmed)

**Evidence:** quests page (same branch)

**Area:** quests: failing, next quest

**Status on 2026-12-13:** Fail fixed and built (plugin checked 2026-12-08: FNV
125 of 126, one quest not in the scoped build, FO3 12 of 12;
`quest.stage_flags`: every unconditioned entry's Fail on the stage's QSDT;
[pipeline](fo4_pipeline.md#stage-fail)); 4 conditioned FO3 Fails, Next Quest
and the unguarded conditioned Complete open

**Mechanism and levers:** Levers: NAM0 needs `--export-only` first; a
conditioned Fail needs a second log entry, unsafe until FO4's choice of
fragment among entries is read in the exe

### <a id="d49"></a>D49: Creatures open doors and swim

**Issue:** [#50](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/50)

**Case:** none yet (a fire gecko; a spore carrier at a door)

**What differs:** Fire geckos don't breathe fire: 41 FNV creatures; the rig has
the clips but no `guns` entry in `creature_rigs.json`. About 91 FNV creatures
on mole-rat template rigs can't open doors that they open in FNV (spore
carriers 58, centaurs 17, giant ants 10, mantises 6). Nightstalkers and giant
rats (97) lose Swims and gain No Combat In Water, so they won't follow into
water (unconfirmed). Rushing is dropped by design; the centaur (100) and
securitron (20× rush distance) lose the most. Not Pushable (11 spore plants)
and No Knockdowns are dropped; Flies has no FO4 counterpart.

Own-rig creatures never dodge: FO4 rolls the combat style's dodge chance but
plays idles under `ActionDodge`, and our rigs have none (read in Fallout4.exe)

**Evidence:** creature behavior page (same branch)

**Area:** creatures: attacks, doors, water

**Status on 2026-12-13:** fixed and built 2026-12-09; the fire gecko passed
`zz_nv_mechanics/03_creatures` (it fights, holds its flame as a gun and hurts
the player); doors and water not checked in game: rig races take Swims, No
Combat In Water and Can't Open Doors from most of the creatures on them
(`creatures.rig_race_flags`; water flags from the model source, doors from base
data). FNV: spore carriers (13) and centaurs (17) open doors; giant rats and
nightstalkers swim; no rig race keeps No Combat In Water. Giant ants (31 of 39
can't), mantises (23 of 29) and securitrons (3 of 50) keep their majority; the
minorities are dead, demo or scripted ones and the Lucky 38 securitrons.

FO3: 3 races, the centaur opens doors. Fire geckos: `nvgecko` has a `guns`
entry (`2hlattackspin`, `ProjectileNode_Fire`, RightHand) and both gecko flames
stand in as `Protectron02RightArmFlamer` copies, as the fire ants' do. No
FormID moves. Case `zz_nv_mechanics/03_creatures` (fire gecko). Rushing,
dodging, Not Pushable and Flies unchanged ([creature
behavior](../reference/fallout_creature_behavior.md#crea-flags))

**Mechanism and levers:** Lever for doors: set or clear the race's Can't Open
Doors from the CREA flag

### <a id="d50"></a>D50: Off Limits cells and doors a quest keeps locked

**Issue:** [#51](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/51)

**Case:** story runs: an NPC walking through a door its quest keeps locked;
sleeping or waiting in an Off Limits cell. Story cases (not yet run):
`zz_fo3_society/02_off_limits` and `zz_nv_society/03_off_limits`: an owner
moved in beside the player in Andale's basement and the Ultra-Luxe penthouse
must fight within 8 s of seeing them; T must open no wait menu in the Republic
of Dave's Capitol and the Followers Outpost (controls: an unflagged interior
opens it); the two trespass settings. The quest-locked doors are not checked

**Owned cells (diagnostics):** FO4 `player.IsTrespassing` reads 0
in Andale's basement (owner faction with Track Crime) but 1 in Mister Burke's
house (NPC owner) and the Ultra-Luxe penthouse (VGundersonFaction, no Track
Crime). Case `owned_cells` in both files reads IsTrespassing, the player's
faction rank and a member's relationship rank in three faction-owned interiors,
none Public, Hand Changed or Off Limits, no XRNK:

| Game | Cell | Owner faction | Track Crime | Member read |
|---|---|---|---|---|
| FO3 | MegatonBillyCreelsHouse 003A33 | MegatonBillyCreelFaction 0428CB | no | Billy Creel 003B5A, Maggie 003B5C |
| FO3 | MegatonTheArmory 003A2B | MegatonArmoryFaction 044CCB | yes | Deputy Steel 044CCC |
| FNV | PrimmGenericHouse01 09A285 | PrimmResidentsFaction 0D7F56 | yes | Ruby Nash 0E2883 |

Laptop run: Billy Creel's house read 0 and the Armory 1; Andale's basement 0
and Burke's house 1. Track Crime is not the cause: FO4's trespass rule
(0x1404c52e0) reads crime reporting, the cell owner, Public / Hand Changed, the
required rank, the player's base faction rank and the friend map (only for
Can Be Owner factions), never Track Crime, and all six tested cells give it the
same inputs. Both 0 readings were the first cell after loading the FO3 save, so
the suspect is session state right after the load: FO3 `owned_cells` now visits
the Armory, the house, then the Armory again, after `settle 15`. The flags
above are FACT DATA Flags2 bit 0 in the export. Owners-present probe (FO3
`owned_cells` visits 4 to 8): Billy Creel and Maggie are disabled and the house
is read at once, after 5 s and after a cell reload, then with both enabled
again, and Billy Creel (a non-member) is moved into the Armory: does an
owner-faction member standing in the cell make FO4 read the player as not
trespassing? Billy's house still read 0 with both disabled. Rule probe: the
test DLL's [`trespass`](fo4_story_tests.md#trespass) step, in the basement and
at `owned_cells` visits 1, 2 and 6, prints the cached bit, the rule called and
re-read with the step that decided it, and every input it reads.

**Cause of the 0 readings (DLL probe and decompile):** Andale's basement
02DC03 and Billy Creel's house 003A33 carried runtime Hand Changed (0x40),
the Armory not; DATA is 0x0001 in the plugin for all three. FO4 sets Hand
Changed only when an NPC unlocks its cell's locked doors (teleport-door lock
code 0x4cb6a0), and every converted Eat did: its vanilla instance's Unlock on
Arrival? is 1. Sleep's Lock Doors? was 0, so none locked again
([Hand Changed](../reference/fallout_ownership_doors.md#hand-changed-an-npc-unlocking-a-door-ends-trespassing)).
Billy Creel unlocks by his own Unlock At Start / End flags, as authored. Fix:
door inputs from the source's own flags
([package door inputs](../reference/fallout_ownership_doors.md#package-door-inputs)),
in PR [#207](https://github.com/ThyMrMan/fo3fnv-in-fo4/pull/207), awaiting a
build.

**What differs:** Off Limits and Can't Wait are kept: `records.pack_cell`
writes the CELL's record flags 0x20000 / 0x80000 (`spike/records.py:595`;
FNV 1 + 9 cells, FO3 3 + 6). Cell Required Rank (XRNK)
is dropped (FO3, 1 cell). Package Lock-door flags (FNV 50, FO3 34 packages;
Unlock at location 11 / 13) reach only the door inputs of Sleep, Eat and
Sandbox copies (PR #207); FO4 has no such flag. FO4's door
gate is FNV's (owners, key, guards in alarm, NPC lockpicking all match, read in
Fallout4.exe) plus one rule: a locked door with no owner on the door or its
cell is open to every NPC's path (read in Fallout4.exe), so quest barriers kept
shut by the lock alone leak.

No code moving NPCs past a refused door was found (`fo4_target.md` R14 stays
unproven). Vanilla FO4 never warns a trespasser (iTrespassWarnings 0): the
owner raises the alarm at once, FNV warns for 10 s. FO3's off-tier lock levels
(62) matter only at 255

**Evidence:** ownership and doors page (same branch)

**Area:** ownership, locked doors

**Status on 2026-12-13:** partly fixed and built (plugin checked 2026-12-08:
FNV 9, HooverDamExt not in the scoped build, FO3 9 of 9): Off Limits and Can't
Wait kept ([cell rules](fo4_pipeline.md#cell-rules), FNV 10, FO3 9 interiors);
trespass warnings 2 at 10 s ([carried
settings](fo4_combat_feel.md#carried-settings), FO4's use of them unverified).

Open: XRNK, unowned quest-locked doors; Hand Changed from Eat packages
(PR #207, awaiting a build)

**Mechanism and levers:** `--import-only`.

Levers left: give unowned quest-locked doors an owner; a package fragment that
locks the door for Lock-door flags on package types with no door input

### <a id="d51"></a>D51: Companions: Aggressive setting, stimpaks and the wheel

**Issue:** [#52](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/52)

**Case:** none yet (FNV: a companion set to Aggressive near a hostile that
hasn't seen the player)

**What differs:** Companions can't be made Aggressive: FO4 hard-codes FNV's
Passive rule for every teammate (0xc7b260: hostile only to what fights it or
the player; Aggression unread), so the default matches, but
`FollowerSwitchAggressive` (53 sites) does nothing (an earlier "passive
companions start fights" reading was wrong). The companion wheel's stimpak
button has no counterpart: no healing or limb restore of a companion outside
FO4's bleedout. No wheel at all (plan G13): its buttons are dialogue topics,
Near / Far only as dialogue choices.

Hiring, trading, the 7-day dismissal and companion perks are unplayed

**Evidence:** companions page (same branch)

**Area:** companions

**Status on 2026-12-13:** open (sized)

**Mechanism and levers:** Lever: an aggressive companion needs a script that
starts combat on nearby hostiles when the variable is 1

### <a id="d52"></a>D52: Vendors: what they buy, restock

**Issue:** [#53](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/53)

**Case:** none yet (sell a gun to a consumable-only vendor, both games)

**What differs:** Some vendors won't buy the player's guns or armor: FNV's
services bits only filter what the vendor shows, ours puts them on FO4's VEND
list, which filters both what the vendor sells and what it buys (0xc68a40, read
in Fallout4.exe), so 33 consumable-only vendors refuse the player's guns and
armor; an actor with no vendor faction can't trade at all. Restock is FO4's
every 2 days, FNV's on weekdays 0 and 3 (twice a week). Vendor repair is built
but unplayed, and its caps never reach the vendor. Refines D20

**Evidence:** vendors page (same branch)

**Area:** vendors: what they buy, restock

**Status on 2026-12-13:** **Buying passes in game (round 2, 2026-12-13):**
Trudy, a food vendor, lists the player's Hunting Rifle at 1565 and a Stealth
Boy at 52. buying fixed and built (plugin checked 2026-12-08: 74 FNV and 46 FO3
factions on the general list; filtered chests FO3 15 of 39, FNV about 22 of
66): every vendor faction takes the general list, and each merchant chest's
container holds only what its vendors' bits show (leveled lists copied where
filtered; FNV 20 of 65 containers, FO3 15 of 39) ([vendor
stock](fo4_pipeline.md#vendor-stock)); restock timing, vendors without a chest
and repair caps open

**Mechanism and levers:** Lever: restock on FNV's weekdays; a vendor faction
for actors with services and no chest

### <a id="d53"></a>D53: Stagger, knockdown and pushes

**Issue:** [#54](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/54)

**Case:** fights (D1, D7–D9 cases): staggers per hit

**What differs:** Ordinary hits stagger in ours, never in FNV: 203 of 210
weapon stand-ins stagger Small or Medium (Stagger None on melee and creature
attacks was tried for D1 and reverted). Weapon enchantments are never exported,
so the Legate's two swords and Mean Sonofabitch lose their knockdown, with any
other weapon ENCH. Scripted pushes are about 12× weaker: FO4's `PushActorAway`
uses the force as given (read in Fallout4.exe), while FNV turns n into (1 −
0.08 × AGI) × (50 + 10n) of the pushed actor, uncapped (the 512 cap is only on
hits; FO3 the same), so FNV's `PushActorAway ref 5` (60 at AGI 5) pushes with 5
in ours (`TES4Polyfill.psc:129–143`).

Super Slam (entry 52) is not built (D39); No Knockdowns (11 actors) was dropped
until #54 and Not Pushable until
[#929](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/929);
Kill Impulse (65 weapons) was lost until
[#502](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/502) ([kill push](../reference/fallout_hit_reactions.md#kill-push))

**Evidence:** [hit reactions](../reference/fallout_hit_reactions.md#ours)

**Area:** hit reactions: stagger, knockdown

**Status on 2026-12-13:** creature bites fixed: `no_stagger_bites` passed
(2026-12-09, `temp/test_queue/2026-12-09_074418`: a radroach at Aggression 2
bites the player, 0 staggers). NPC bashes don't stagger, read in Fallout4.exe
(2026-12-09): a bash takes the same path as any hit (0xe38100 → 0x6cb910 →
0x6cbb50: weapon stagger + the current attack's Stagger Offset + Size
difference, clamped 0–4; no bash setting). Lucas's `meleeAttackGun` comes from
`F3NV_HumanRacePaced` (−7) and his rifle copy has Stagger None, so his bash is 0. Every NPC that fights is paced: FO3 1,910 of 2,002 NPCs and FNV 3,620 of
3,666; the rest are holotape and radio speakers and races with no attacks.

The one stagger in the run was FO3's own `StockholmScript`: at 10 health or
less it runs `Player.PushActorAway Stockholm 25` and kills him, which is why
the trace names the player. His health was that low because the case set it
before his leveled actor loaded, and `setav aggression 2` fails in FO4's
console (Aggression is the engine's AVIF 000002BC), so Stockholm never fought
(dead 1 s in). The case now sets health after loading, checks it, and sets
Aggression through `cf "Actor.SetValue"`; rerun `10_no_stagger` ([bash
stagger](fo4_combat_feel.md#bash-stagger)).

Enchantments and push force built, not checked in game; No Knockdowns and Kill
Impulse open (no FO4 field).

2026-12-12: its failures in the fo3_mechanics runs `2026-12-09_200138`,
`2026-12-10_183103` and `2026-12-11_071438` don't count: `water_rads` had left
AI detection off until `skill_book` in all three
([detection](fo4_story_tests.md#detection)).

**The rerun passed (2026-12-13,
`temp/test_queue/2026-12-13_033757/fo3_mechanics`):** Stockholm's hits land on
Lucas and stagger nobody, nor does Lucas's return fire, nor the radroach's
bites. Push force and weapon enchantments are still unchecked

**Mechanism and levers:** **Fixed in code (2026-12-08):** every weapon copy has
Stagger None (FNV build 215 of 222 copies change, FO3 123 of 130; the D1 revert
was "no change for Kendall", not a regression), and every converted attack
Stagger Offset −7, so creature bites and race Size stagger no one either (28
more of Fallout4.esm's 41 attack races get a paced copy; [no
stagger](fo4_combat_feel.md#no-stagger)); FO3/FNV are the source of truth
(user, 2026-12-08); the FO3/FNV export carries WEAP EITM and a copy's object
effect carries FNV's enchantment effects with their conditions (FNV 18 of 50
enchanted copies gain effects, FO3 17 of 17; [weapon
hits](fo4_pipeline.md#weapon-hits)); `TES4Polyfill.PushForce` gives FNV's force
(190 converted call sites in the local corpus).

Needs `--export-only`, then the import, and `--scripts-only` for every
masterless plugin. Run: the Legate fight or Mean Sonofabitch on an NPC, and a
melee fight for staggers.

The impulse units differ: one of FO4's physics units is ten of FNV's, so the
"about 12× weaker" push above was near right and the fix of 2026-12-08 ten
times too hard. #929 corrects it, with the push of bullets, explosions and hits
([push units](../reference/fallout_hit_reactions.md#push-units))

### <a id="d54"></a>D54: Stealth Boys and cloaks hide the player

**Issue:** [#55](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/55)

**Case:** none yet (use a Stealth Boy beside a guard, both games)

**What differs:** Cloaks are weaker in ours: FNV hides fully at any magnitude,
FO4 reads the value as a percentage and only 100 hides fully (read in
Fallout4.exe), so the Stealth Boy (75) leaves the player 25 % visible, FO3's
cloak spell likewise, and Anchorage's stealth armor (5) 95 %. Doc fix:
`fo4_perks.md` treats 99 as full hiding. Our Stealth Boy lacks FO4's player
image-space transition, and the Anchorage armor loses its shimmer (effect left
out). Our cloaks survive attacks, as in FNV: FO4 breaks only Invisibility-type
cloaks (on activating, a melee hit or a spell cast), and every cloak of ours is
the Chameleon type, which should stay

**Evidence:** stealth field page (same branch)

**Area:** stealth boys, cloaks

**Status on 2026-12-13:** Round 2 (2026-12-13): a Stealth Boy gives
Invisibility 100 in game. Whether it hides the player is not shown: Trudy had
already lost the sneaking player before it was used. strength fixed and built
(plugin checked 2026-12-08: Stealth Boy 100 in both games, the Anchorage armor
not checked; `consumable_effects.fo4_magnitude`: Stealth Boy item and spell in
both games, Anchorage stealth armor, all 100; `fo4_perks.md` corrected); image
space and armor shimmer open

**Mechanism and levers:** Lever: —

### <a id="d55"></a>D55: Sneaking past someone avoids their greeting

**Issue:** [#56](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/56)

**Case:** none yet (sneak past an NPC who greets in passing, both games)

**What differs:** Sneaking no longer avoids a passing greeting: FNV refuses one
while the player sneaks, FO4 only for a fully invisible player (0xca2b90, read
in Fallout4.exe). FO4 also needs line of sight, reaches 175 units (FNV 150) and
greets every 15 s (FNV 20). Force greets run only in the high and middle-high
process in FO4, so a distant greeter finishes its ForceGreet without greeting
and re-runs within 15 s. For story runs: FNV speaks a lone Goodbye GREETING in
the world with no menu and opens nothing when no GREETING is valid, so a talk
that opens no menu in both games is the route's state, not ours (our shared
scene's match is unchecked)

**Evidence:** dialogue start page (same branch)

**Area:** greetings

**Status on 2026-12-13:** The reach and timer read 150 and 20 in game (round 2,
2026-12-13); the sneaking test is still unseen. fixed and built 2026-12-09, not
checked in game: every converted HELLO line opens with `IsSneaking == 0` on
PlayerRef, ANDed ahead of its own conditions (`say_topics.UNSNEAKED`; FO3
2,338, FNV 1,074, DLCs 609 lines; [hello sneak](fo4_pipeline.md#hello-sneak));
greeting reach and timer carried (fAIMinGreetingDistance 150, fAIGreetingTimer
20, FO4 175 / 15). Only HELLO checks for sneaking in the source; GREETING,
force greets and NPC chats are unchanged.

Side effect: a script's `Say HELLO` (FO3 8, FNV 11 calls) is also refused while
sneaking.

Open: FO4's line-of-sight need, FNV's shared 30 s fHelloCooldownTime, force
greets in the low process. No case: no step observes a line not spoken

**Mechanism and levers:** Lever: a sneak condition on converted HELLO lines

### <a id="d56"></a>D56: People between packages stay put, and finish their walks

**Issue:** [#57](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/57)

**Case:** story runs: an NPC leaving a post between scheduled packages, or
repeating a finished Travel or ForceGreet

**What differs:** When none of an NPC's packages is valid, FNV keeps the
current one; FO4 falls to the Default Package List (picker 0xc57a20, read in
Fallout4.exe), and ours keeps the stand-in's `DefaultMasterPackageList`, so the
NPC sandboxes, sits or patrols instead. A finished package re-runs within 15 s
in FO4 unless Once Per Day; FNV parks it until the list changes. Must Reach
Location (1,050 FNV packages) and Continue If PC Near (364) are dropped, so an
NPC re-picks mid-walk and switches package while the player talks nearby (FO4's
bit 9 unconfirmed).

Duration-0 schedules: FO4's reading unconfirmed

**Evidence:** AI packages page (same branch)

**Area:** packages: fallback, repeats

**Status on 2026-12-13:** fixed in code on `ThyMrMan/Found-Difs` (1f8777ca),
merged into `fo4-testing` 2026-12-13, built 2026-12-13, not played: an actor
with no valid package falls back to its default package list, which steps aside
while one of its own packages runs (FNV 783 NPC_ + 138 CREA, FO3 85 + 27, plus
the DLC). FO4 ignores Must Reach Location, so untimed walks get Must Complete
(FNV 197, FO3 133). Continue If PC Near is copied (FNV 364, FO3 89). A set hour
with duration 0 gets 60 minutes (FNV 12, FO3 34, Anchorage 1, Zeta 1). "Re-runs
within 15 s" was wrong: FO4 parks a finished package as FNV does.

Unsure: whether a kept sandbox visibly restarts near the player
(fo4_pipeline.md#package-fallback, #package-holds)

**Mechanism and levers:** Lever: a DPLT pointing at an empty form list (a
missing DPLT falls to the engine's default list)

### <a id="d57"></a>D57: Sneak skill decides how well the player hides

**Issue:** [#58](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/58)

**Case:** none yet (sneak past a guard at Sneak 100 and at Sneak 0, both games)

**What differs:** The FNV Sneak skill doesn't change how well the player hides:
FO4's own Sneak value (0x37F) is set by nothing in Fallout4.esm or our build,
so the player sneaks on 5 × Agility plus FO4 perks (read in Fallout4.exe and
Fallout4.esm). A Sneak 100 character hides no better than a Sneak 0 one of the
same Agility

**Evidence:** stealth / player stats pages (same branch)

**Area:** sneaking

**Status on 2026-12-13:** **Round 2 (2026-12-13) could not tell:** Trudy saw
the player standing but not sneaking beside her, at Sneak 0 and at 100 alike,
so the two skills could not be compared. fixed and built (plugin checked
2026-12-08: both `FNV_CombatRules` entries, +1 × TES4Sneak and −5 × Agility):
`FNV_CombatRules` adds the helper's Sneak and takes off 5 × Agility on Mod
Detection Sneak Skill (57, applied at 0xcc08b1), so the player and NPCs hide on
their FNV skill, creatures on 0 ([sneak skill](fo4_pipeline.md#sneak-skill));
FNV's level, new-player and armor terms open

**Mechanism and levers:** Lever: the remaining FNV terms (level difference,
new-player bonus, armor penalty)

### <a id="d58"></a>D58: Hardcore: the remaining differences

**Issue:** [#59](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/59)

**Case:** `zz_mechanics/02_time_scale` checks the pace's cause, TimeScale (not
run yet); FNV Hardcore needs over an hour have no case

**What differs:** Hardcore needs rise 1.5× slower in real time: the same points
per game hour (12 / 4.8 / 2.4) at TimeScale 20 against FNV's 30 (D19). Ours
still kills at 1000, as FNV (FO4 Survival never kills from needs), and keeps
FNV's mild stage penalties and full pace in sleep. Hardcore stimpaks heal 5 a
second for 6 s, FNV's rule. Ammo weighs only through F3NV.dll's difficulty
test; without the DLL it is weightless off Survival. Picking Survival with an
FNV Hardcore character lost Survival's respawn, overweight and companion rules
when `ShutdownHardcore` ran; they are kept now
([rules](fo4_hardcore.md#survival-rules), not played)

**Evidence:** hardcore needs page (same branch)

**Area:** Hardcore needs

**Status on 2026-12-13:** pace fixed and built (TimeScale 30, see D19;
[Hardcore](fo4_hardcore.md#drift)); the rest open

**Mechanism and levers:** Lever: —

### <a id="d59"></a>D59: Challenges

**Issue:** [#60](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/60)

**Case:** none yet (FNV DLC: a scripted challenge such as a Dead Money one; a
Gun Runners' Arsenal kill-list challenge with the wrong victim)

**What differs:** 50 scripted DLC challenges never count (DM 14, HH 7, LR 9,
OWB 20): type 13 is left out and IncrementScriptedChallenge has no command row
(134 TODO lines). GRA filters are dropped: all 9 kill-list challenges count any
victim (`Filters.victims` ignores SNAM), and the weapon filter skips 5
kill-category, 2 kill-form challenges and Sic Semper Tyrannis. Hit and damage
challenges (34 FNV, 4 GRA) move only with the F4SE plugin. Progress messages
show on every crossing, FNV's only on an exact interval. Two misc-stat, the
acquire-list and the craft challenges are left out

**Evidence:** challenges page (same branch)

**Area:** challenges

**Status on 2026-12-13:** fixed: `zz_nv_mechanics/01_gra_challenge` passed
(2026-12-09): Dyin' Ain't Much of a Living and A Slave Obeys count their listed
victims, White Line Nightmare ignores one off its list. Before that build, a
defect: 6 of GRA's 21 challenges (A Slave Obeys, Dyin' Ain't Much of a Living,
Sic Semper Tyrannis, Overkill, The Same Could Be Said, Vault 13's Revenge) got
an empty victim list, so `F3NV_ChallengeSource` never counts them. Their actors
are FalloutNV.esm's; the defect was fixed in that build ([victims a master
built](fo4_pipeline.md#challenges-dlc-filters)).

The fix: the 50 scripted challenges count through IncrementScriptedChallenge
([scripted](fo4_pipeline.md#challenges-scripted)); SNAM filters the victim of
kill, hit and damage challenges (10 GRA) and the weapon filter covers every
kill type (8 GRA) ([DLC filters](fo4_pipeline.md#challenges-dlc-filters));
progress shows only on an exact multiple of the interval, 100 when it is 0, as
FNV.

Open: hits need the F4SE plugin; the two misc stats, acquire-list and craft
challenges (levers: the player alias's `OnItemAdded` with an item filter, the
crafting menu); a critical counting twice on FNV's plain-hit challenges
(unconfirmed)

**Mechanism and levers:** `--import-only` (the four story DLCs, GRA),
`--scripts-only` (the four story DLCs, for the command, and every masterless
plugin, for the static scripts)

### <a id="d60"></a>D60: Music in dungeons and fights

**Issue:** [#61](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/61)

**Case:** the combat music settings only, `unmet` in
`zz_fo3_world/01_settings` and `zz_nv_world/01_settings` (not run yet). What
plays has no case: no step reads the current music

**What differs:** FO3 loses most of its music: 237 interiors with folder music
(DefaultDungeon, Public, Base) play silence (`music.py:152`, right for FNV,
which ships no default folders), and FO3 exteriors have none (WRLD ZNAM always
silence, exterior XCMO ignored: 8 worldspaces, 107 cells). FNV's battle music
(65 controllers, 44 regions, dungeon battle loops) is replaced by FO4's, and
combat music starts and stops on FO4's settings (start ratio 15 against 100,
nearby fight 2500 against 500). Night music switches at 20:00 (FNV 18:00 or
19:00).

Faction music plays by reaction alone. Death and success stingers are FO4's.
`PlayMusic 1NoMusic` does nothing

**Evidence:** music page (same branch)

**Area:** music

**Status on 2026-12-13:** FO3 interior and worldspace music fixed and built
(plugin checked 2026-12-08: DefaultDungeon 171, Public 34, Base 20,
TranquilityLaneLP 7 interiors, 23 worldspaces; `music.py`;
[pipeline](fo4_pipeline.md#music)). FNV's combat music settings are written
(`combat_feel.py`). **On 2026-12-31,** written and not built: battle music by place with its intros
and outros, FO3's with its finales ([battle music](fo4_pipeline.md#battle-music)),
and FNV's day, 7:00 to 19:00. `PlayMusic 1NoMusic` does nothing in FNV
either. Open: a faction member near, FO3's death and level-up sounds

**Mechanism and levers:** Levers: a palette of the folder's files in
`Music.music_type`; the worldspace's ZNAM (else `DefaultExplore`) as its music
type; FNV's five fCombatMusic\* settings; FO3's `special\death.mp3` on default
object `SMTD`

### <a id="d61"></a>D61: Weather: rain, night sky and weather sounds

**Issue:** [#62](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/62)

**Case:** `zz_fo3_world/02_weather`, `zz_nv_world/02_weather` (not run yet):
class (`IsCloudy`, `IsPleasant`, `IsRaining` with Honest Hearts' rain) and a
transition-0 weather blending in within seconds. The night weather's share and
weather sounds have no case

**What differs:** Climate globals are dropped (`weathers.py:86`), so
NVDefaultClimate rolls its night-sky weather half the time instead of about 1 %
where no region covers the player. Every converted weather is pleasant and dry
(DATA from CommonwealthClear): Honest Hearts' rain never falls and FNV's 13
cloudy weathers fail cloudy checks and region sounds. Transitions run 0.30 h
for every weather (FNV 0.25 h at 255, 36 s at 0). ForceWeather / SetWeather
lose FNV's override flag (8 vanilla calls, e.g. HVDustStorm), so 11
ReleaseWeatherOverride calls release nothing.

Weather length matches. Weather visibility shortens only how far NPCs see, not
fog or rendering (Fallout4.exe); our weathers keep CommonwealthClear's, so
FNV's fog and rain never shorten NPC sight

**Evidence:** weather page (same branch)

**Area:** weather

**Status on 2026-12-13:** fixed and built (plugin checked 2026-12-08: 14
weathers a game): climate globals kept, FNV's DATA (class, fades, thunder,
transition rescaled to FO4's) on every weather, rainy ones on CommonwealthRain
([weather data](fo4_pipeline.md#weather-data)); FO3/FNV keep the override flag
(every flagged call has its release; [weather
override](fo4_pipeline.md#weather-override)); weather sounds and NPC sight in
fog open

**Mechanism and levers:** Lever: FNV's SNAM weather sounds

### <a id="d62"></a>D62: The Moon, not a red planet, in the night sky

**Issue:** [#63](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/63)

**Case:** `zz_fo3_world/04_night_sky`, `zz_nv_world/04_night_sky` (not run
yet): four `shot` pictures of the sky at 23:00, judged by eye

**What differs:** The night sky shows a red, Mars-like planet instead of the
Moon: `weathers.climate` copies FNV's TNAM whole, and its moon byte 0x83 sets
the Masser bit, which FO4 draws with a Mars-like texture; FO4's Moon is the
other bit (read in Fallout4.exe by the mechanics session; the copy checked in
code)

**Evidence:** weather page (same branch)

**Area:** weather: night sky

**Status on 2026-12-13:** fixed and built (plugin checked 2026-12-08):
`weathers.moons` writes FNV's moon on FO4's Secunda bit with its phase days
(0x83 → 0x43; FNV 28 of 31 climates, FO3 15 of 18) ([weather
data](fo4_pipeline.md#weather-data))

### <a id="d63"></a>D63: V.A.T.S.: how slow time runs while choosing targets

**Issue:** [#64](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/64)

**Case:** none yet (open V.A.T.S. and watch the world, both games)

**What differs:** V.A.T.S. target select doesn't slow time the way our code
intends: `combat_feel.VATS_SLOW` (0.02) goes to fVATSTimeMultTargetSelect,
which FO4's V.A.T.S. menu reads through its state table (a pointer table the
xref tool misses) as the world time in target select, and also as the player's
AP regen there, so ours ran target select at half FO4's speed and AP regen at 2
% ([V.A.T.S. time](../reference/fallout_vats.md)). An earlier reading that FO4
uses it only for AP regen was wrong

**Evidence:** FO4 combat page (same branch)

**Area:** V.A.T.S.: time

**Status on 2026-12-13:** fixed and built 2026-12-09
(`zz_mechanics/12_settings` read the values in game,
`temp/test_queue/2026-12-09_032433`): fVATSTimeMultTargetSelect is no longer
written, so Fallout4.esm's 0.04 applies; `VATS_SLOW` removed. Target select now
runs at FO4's 0.04 of real time; FO3/FNV pause there (◇ inferred)

**Mechanism and levers:** Done. A pause (0) would match FO3/FNV if their pause
is confirmed; FO4 may need a non-zero value

### <a id="d64"></a>D64: Crash from an activation loop in DLC03EnclaveBase

**Issue:** [#65](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/65)

**Case:** run, 2026-12-04: Broken Steel quest sweep, DLC03EnclaveBase

**What differs:** The game crashed at `setstage DLC03EnclaveBase 98` (that
stage only runs `resetai` on two refs), 4 min up: an access violation on the
Papyrus thread in `HandlePolicy` under an `ActivateRef` → activate event chain,
with `FALLOUT3_DLC03FieldControllerSCRIPT` and Broken Steel refs 0A004C57 and
0A005BC3 on the stack. The field controller's `activate self` goes through
`TES4_TwoStateActivator.DefaultActivate`, which activates with default
processing only, so it is not OnActivate recursion. 1 crash in 1 sweep

**Evidence:**
`temp/test_queue/2026-12-04_220212/sweep_BrokenSteel/logs/evidence/game_1/crash-2026-12-05-04-57-19.log`

**Area:** scripts: activation

**Status on 2026-12-13:** cause found by another session 2026-12-12, fixed
(1851cd92, merged 2026-12-12) and built, not played: round 1 (2026-12-13) ran
six Broken Steel quests without a freeze, but not `DLC03EnclaveBase`, where the
fault is.

Cause: Broken Steel's panel 4C57 and dummy 5791 are each other's activate
parent, and FO4's ActivateRef has no loop guard; only a blocked reference stops
it, and our BlockActivation ran only in OnLoad, which never came as the cell
was not loaded. It now also runs in OnInit (4 such loops in 16 plugins, all
Broken Steel). Needs `--scripts-only` for the FO3/FNV plugins, then that
quest's sweep

**Mechanism and levers:** The run was at stage 50, whose fragment runs
`DLC03EMB01FieldPanelREF.Activate(DLC03EMB01FieldPanelREF)`; the sweep's next
line (98) found the game gone. Decompiled (Ghidra, FO4 1.11): the panel's
`ActivateRef` (`0x1405144b0`) activates its activate children (`0x1405650f0`).
One child's `SendActivate` builds the event's script arguments (`0x141089e10`),
and `GetHandleForObject` (`0x14109a4f0`) calls through a reference whose vtable
is garbage (`+0x190` holds 3). That reference was freed or was never one. The
panel has 7 children (trigger `5BC3`, an actor `622D` on `marker_creature.nif`,
the dummy `5791`), and `5791` is also the panel's own activate parent, a cycle
Fallout 3 authored.

No defect in our data or code found yet; the next Broken Steel sweep shows
whether it repeats

### <a id="d65"></a>D65: Freeze at a load in Point Lookout

**Issue:** [#66](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/66)

**Case:** run, 2026-12-04: Point Lookout quest sweep, DLC04MQ02LD

**What differs:** The game stopped answering: loading the start save for
DLC04MQ02LD queued on the main thread and never ran in 81 s; no crash log. The
relaunch ran the 8 cases left

**Evidence:** `temp/test_queue/2026-12-04_220212/sweep_PointLookout/run.log`
line 342

**Area:** engine: load

**Status on 2026-12-13:** open until played; cause found by another session
2026-12-12 (the D83 fault), fixed (57461be8, ab783b8b, merged 2026-12-12) and
built.

Round 1 (2026-12-13) had no freeze at a load, but its Point Lookout job stopped
at [D89](#d89) before the bad spot; round 2 goes to both spots ten times.

Cause: 23 all-water terrain LOD tiles (19 Point Lookout, 4 WastelandNV: 20,-48;
20,-52; 28,12; 32,8) had a land shape with no triangles, so FO4 asked for
0-byte index buffers, which corrupt its buffer heap (`D3DBufferHeap`): a later
free crashes or loops forever. In an emulator running the exe's own code: 275
runs without such buffers, no fault; 462 with two each, 19 crashes and 20
endless loops. That this freeze is that loop is inferred (no dump). Needs
meshes rebuilt and repacked for FalloutNV and Point Lookout, then the Point
Lookout teleport several times

**Mechanism and levers:** Not known; seen once

### <a id="d66"></a>D66: Klaxon lights turn on

**Issue:** [#67](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/67)

**Case:** run, 2026-12-04: Zeta and FO3 quest sweeps; spot case
`zz_fo3_spots/03_zeta_klaxon` (not run yet): DLC05Asm stages 7 and 19 run with no
Papyrus error from the stage or `KlaxonLightScript`, the klaxon sound ref as the
control. The light's own state is not read: no step reads a script property

**What differs:** A light's script is lost. FO3/FNV lights can carry a script
(`KlaxonLightScript` on klaxon glows: Zeta's `DLC05ASMKlaxonGlowREF`, MQ11's
`PrimeKlaxLight01/02`, the museum's and the National Guard depot's klaxons).
Our light record has no script, so every property typed by that script fails to
bind ("is not the right type", 17 times in the Zeta sweep) and the stage that
turns the klaxon on calls `Activate()` on None (DLC05Asm stages 7 and 19). 16
scripted lights in the 11 plugins (FO3 3, FNV 4, Anchorage 2, OWB 3, Zeta 2,
Broken Steel 1, Lonesome Road 1)

**Evidence:** the sweeps' `Papyrus.0.log`; `fo4_import/spike/records.py`
`pack_ligh`

**Area:** records: LIGH

**Status on 2026-12-13:** fixed and built (plugin checked 2026-12-08: scripted
lights FO3 3, Zeta 2, FNV 4).

Round 1's MQ11 and Zeta logs (2026-12-13) hold no klaxon binding error, but
Zeta's `DLC05Asm` was not run and nobody has seen a klaxon turn on. None could
have: the glow's mesh had lost its light and its flashing until
[#1009](fo4_pipeline.md#mesh-lights) (not built, not played)

**Mechanism and levers:** FO4's LIGH takes VMAD (xEdit `wbDefinitionsFO4.pas`);
`pack_ligh` now writes the light's SCRI conversion (`cell.py` `_make`)

### <a id="d67"></a>D67: The Pitt's riot slaves

**Issue:** [#68](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/68)

**Case:** run, 2026-12-04: The Pitt quest sweep, DLC01Quest03; spot case
`zz_fo3_spots/02_pitt_riot_slaves` (not run yet): at stage 55 the first riot trigger
enables slaves 1A–1C, and stage 155 disables all nine

**What differs:** The riot's nine slaves (`DLC01RiotSlave1AREF` to `3CREF`)
don't bind to the quest script: their property is typed
`FALLOUT3_DLC01CombatSlaveSCRIPT` and the bound actor (0CC556A5 for 1A) "is not
the right type", 16 times each, so the stage that disables them acts on None.
Their base `DLC01LvlSlaveCombatMove` names that script but takes its script
from its template `DLC01LvlSlaveCombat` (template flags 991, Use Script set)

**Evidence:** `temp/test_queue/2026-12-04_220212/sweep_ThePitt/`; export
`ThePitt.esm/NPC_.txt` 0100A9C8

**Area:** scripts: property types

**Status on 2026-12-13:** fixed and built (plugin checked 2026-12-08: the nine
riot slaves' base carries the combat script). `DLC01Quest03` ran to stage 205
on 2026-12-13 with no riot slave binding error (16 each before); the riot
itself is not watched

**Mechanism and levers:** The built chain was right (slave base →
`DLC01LvlSlaveCombat` → list `DLC01EncCombatSlave` → leaf NPCs carrying the
script through FO4's Script slot), yet the VM still refused to bind, so the
base itself needs the script. `Npcs._template_script` now writes a Use Script
template actor's own SCRI when every actor its chain draws runs that script
(FO3 286, FNV 666 such actors; 8 each name a script their chain never runs and
stay without). Vanilla does the same: 68 Fallout4.esm template actors take the
template's script and carry their own VMAD

### <a id="d68"></a>D68: The Zeta samurai sits to meditate

**Issue:** [#69](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/69)

**Case:** run, 2026-12-04: Zeta quest sweep, DLC05SamuraiScenes; spot case
`zz_fo3_spots/01_zeta_samurai` (not run yet): with `DLC05Wake` at 2, stage 10 enables
the marker and the samurai sits on it (GetSitting 3)

**What differs:** `DLC05SamuraiFloorSitMarkerRef`, a furniture marker the
samurai is moved to, is typed `Actor` because a stage calls `.evp` on it (an
actor-only command). The VM refuses to bind it, so stage 10's `Enable()` acts
on None and the samurai's `MoveTo` the marker fails: he doesn't sit to meditate

**Evidence:** `temp/test_queue/2026-12-04_220212/sweep_Zeta/run.log` lines
504–519; export `Zeta.esm/QUST.txt`

**Area:** scripts: property types

**Status on 2026-12-13:** fixed and built (checked 2026-12-08: the compiled
scene script takes the marker as an ObjectReference), not yet checked in game

**Mechanism and levers:** An actor-only call made the property `Actor` whatever
record it names. `ScriptConverter._actor_receiver` now keeps a placed non-actor
(REFR) `ObjectReference` and casts at the call (`(X as Actor)`); FO4's
`TES4Polyfill.EvaluatePackage` ignores None, as FO3 ignored `evp` on a marker

### <a id="d69"></a>D69: Fallout 3's own karma rules

**Finished: no difference; the lock karma is in D21**

**Case:** none yet (FO3: kill an evil and a good NPC, pick an owned lock
unseen)

**What differs:** Fallout 3's karma rules are its own, and ours follows FNV's
for both games. FO3 kill karma: +100 only for a very evil victim, 0 for an evil
one, −100 / −25 for anyone else in a Track Crime faction. Picking an owned lock
is a theft in FO3: the steal alarm if the owner is around, else −5 karma
unseen; FO4's own lockpick crime covers the alarm (read: 0x106d870), and the
unseen −5 is charged since 2026-12-14 ([D21](#d21))

**Evidence:** crime page (mechanics branch), read in Fallout3.exe

**Area:** karma (FO3)

**Status on 2026-12-13:** no difference (checked 2026-12-09): the FO4 standings
quest takes `amount_table(settings, game_of(export))`, whose `fallout3` row
gives Fallout3.esm and its DLCs FO3's kill karma (very evil +100, evil 0,
others in a Track Crime faction −100 for an NPC, −25 for a creature). The row's
"follows FNV for both" was wrong.

The unseen −5 for picking an owned lock: [D21](#d21)

**Mechanism and levers:** Lever: our karma story events branch by game when
they read the victim's alignment

### <a id="d70"></a>D70: How quickly people notice the player

**Issue:** [#70](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/70)

**Case:** none yet (an ambush or sneak case: time from line of sight to
`OnCombatStateChanged`; a dark room)

**What differs:** Detection runs on FO4's rules. FO4 rechecks detection every
1–2 s, FNV every 0.3 s, so a converted NPC notices a target up to several
seconds later. Light counts far less indoors in FO4 (× 0.33 + 15, capped at
150, against FNV's × 1.4), so dark rooms hide the player less. FO4 needs an NPC
to detect the player before it greets (0xd11495), as FNV does: FNV's passing
greeting also needs the NPC to detect the player, the player not sneaking,
within 150 units ([greetings](../reference/fallout_dialogue_start.md), read),
so this is no gap.

`GetDetectionLevel` reads become 0 or 3 from `IsDetectedBy`, which matches
FNV's two stored values

**Evidence:** detection page (mechanics branch), read in Fallout4.exe

**Area:** detection

**Status on 2026-12-13:** times, distances and sound: the eight settings read
right in game (2026-12-13, `15_detection`); how soon an NPC notices is not
measured. Light fixed in code on `ThyMrMan/Found-Difs` (1f8777ca), merged into
`fo4-testing` 2026-12-13, built 2026-12-13, not played: the sneak light term
uses the source's settings (fSneakLightMult and its exterior one 1.4,
fDetectionSneakLightMod 0, iLightLevelMax 100, iLightLevelInteriorMod 0; read
in FO3's exe at 0x8857d0, New Vegas inferred). Still different: the Sneak skill
counts less in full light, FO4 shadow armor works only below light 36, and
converted lights' brightness in FO4 units is unmeasured
(reference/fallout_detection.md#light)

**Mechanism and levers:** Sneak skill: [D57](#d57). The detection settings are
among [D17](#d17)'s open groups

### <a id="d71"></a>D71: People talk too much in fights and in towns

**Issue:** [#71](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/71)

**Case:** `zz_fo3_society/04_chatter` and `zz_nv_society/04_chatter`, a
measurement with the [`talking`](fo4_story_tests.md#talking) step: lines
begun a minute by three or four people in Moriarty's Saloon and the Prospector
Saloon over 180 s, and by Lucas Simms or Sunny Smiles attacking a player who
never strikes back over 60 s. Each is checked against twice a rate made from the
source's timers (town 2.3 a person a minute, fight 3.4), a model until the TTW
and New Vegas recordings of the same files (`ttw_chatter`, `fnv_chatter`) give
the source's own count. `fnv_chatter` (2026-12-16): the four in the Prospector
Saloon begin 0 lines in the 180 s, as ours do, and Sunny 3 in the 60 s; ours
began 10 before [#256](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/256)'s
fix and 1 on 2026-12-28

**What differs:** NPCs talk far more. Combat barks: Fallout4.esm sets
fCombatSpeakAttackChance 0.6 and fCombatSpeakHitChance 0.3, FalloutNV.esm and
Fallout3.esm 0.01 for both (checked in the exports), and our converted Attack
and Hit lines play under FO4's values. NPC-to-NPC chats: FO4 rolls 100 % every
45–90 s within 1500 units, FNV 25 % every 30–60 s within 2000 (1000 indoors);
each of our chats is its own quest with a 24 h reset, which limits repeats

**Evidence:** dialogue start page (mechanics branch)

**Area:** chatter

**Status on 2026-12-27:** hit barks carried, with FNV's shared 2–4 s timer in
`F3NV.dll` ([hit barks](fo4_combat_feel.md#hit-barks)); NPC chat settings
carried. Attack barks
([#256](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/256)) fixed in code,
not built: Sunny Smiles spoke 10, 11 and 10 times in 60 s because Fallout4.esm
waits 5 s between attack lines where both sources wait 5–30 s
([attack barks](fo4_combat_feel.md#attack-barks)). No game reads
fCombatSpeakAttackChance. Lucas Simms says no attack line at all
([#509](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/509))

**Mechanism and levers:** Lever: the GMSTs in our plugin, which also
changes vanilla FO4 actors (barks are in [D17](#d17)'s open groups)

### <a id="d72"></a>D72: Companions: hidden while the player sneaks, stronger with Charisma

**Issue:** [#72](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/72)

**Case:** none yet (hire Boone, Charon or Dogmeat; sneak, draw, fight)

**What differs:** New Vegas companions miss two FNV rules. While the player
sneaks and neither is in combat, FNV's detection score (0x8A0D10) returns -100
for a teammate, so nobody detects one; FO4 has no such test. FNV multiplies a
teammate's weapon damage (0x644CE0), DR and DT (0x9B5A30) by 1 + 0.05 × the
player's Charisma; FO4 doesn't. FO3 has neither rule. Two earlier leads were
wrong: FO4's stealth meter (0xDB66B0) already skips teammates, so
`SetNotShowOnStealthMeter` does nothing useful, and drawing with the player
(`TeammateReadyWeapon_DO`, 0xD13053) is FO4's own rule, not found in FO3 or
FNV.

Friendly fire matches: FNV's hire scripts call `SetIgnoreFriendlyHits 1`, which
ours converts

**Evidence:** followers page (mechanics branch); FO4's hit handler 0xcd7016

**Area:** companions

**Status on 2026-12-13:** **Round 2 (2026-12-13): half shown.** Fallout 3's
control passes: Lucas still detects Jericho while the player sneaks. In New
Vegas Trudy loses Boone when the player sneaks, but she did not find him again
once he was no teammate, so that does not prove the rule. The Charisma bonus is
untested: Boone never fired at Doc Mitchell (0 shots in both 20 s spans).

Before that: cause found by another session, fixed and built 2026-12-13
(e63f3076, F3NV.dll 12), not played

**Mechanism and levers:** For teammates from FalloutNV.esm or a plugin with it
as a master: `companion.cpp` leaves out FO4's detection score (call at
0xDF2486) for a hidden companion, and `FalloutDamage` applies the Charisma
factor ([companion rules](../reference/fallout_followers.md#companion-rules)).
In play, F3NV.log should say "companions hidden while sneaking: hooked".

Open: the bonus also raises a companion's explosion damage, not confirmed for
FNV. Wheel and essential: [D6](#d6), aggression: [D51](#d51)

### <a id="d73"></a>D73: Disarming a mine gives no XP

**Issue:** [#73](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/73)

**Case:** `own_mine`; none for the XP

**What differs:** Disarming a mine gives no XP (FNV 5), and FO4 counts the
player's own mines as Mines Disarmed. Trapped tripwires, bouquets and
mailboxes are no longer V.A.T.S. targets (`setVatsTarget` dropped)

**Not a difference (2026-12-14):** the player's own mine does not hurt them in
FO3 or FNV either ([why](../reference/fallout_explosives.md#own-mines)). This
row said it did, from the setting's name and value.

**Evidence:** explosives page (mechanics branch)

**Area:** explosives

**Status on 2026-12-14:** disarm XP fixed in `F3NV.dll` 15, not played
([disarm XP](../reference/fallout_explosives.md#disarm-xp)). V.A.T.S. targets
open: FO4 has no object targets at all
([why](../reference/fallout_explosives.md#vats-objects)).

**Mechanism and levers:** Falloff, flags and the mine delay: [D22](#d22)

### <a id="d74"></a>D74: Small V.A.T.S. and aim differences

**Finished: no difference**

**Case:** none yet (both games)

**What differs:** Smaller V.A.T.S. and aim differences. `weapon_vats.AP_CLASS`
gives type 12 Mine (FNV: outside the table) and type 13 Thrown (no such setting
in FalloutNV.esm, so no value). FO4 rolls the shown chance per shot and fires a
miss 5° past the target (read in Fallout4.exe; FNV's ranged roll unread).
Fallout 3 NPCs ignore WEAP Spread: Fallout3.esm zeroes the condition spread
table, so an FO3 NPC's cone is WEAP Min Spread + S × 15°

**Evidence:** V.A.T.S. and ranged combat pages (mechanics branch)

**Area:** V.A.T.S., aim

**Status on 2026-12-13:** no difference (read by another session, 2026-12-12)

**Mechanism and levers:** AP classes: all 25 weapons of types 12 and 13 in the
16 plugins carry Override - Action Points, so their own cost is written and
`AP_CLASS` is never used for them. Roll: FNV rolls the shown chance once per
shot as it is queued (vatsmenu.cpp:2147), FO4 per shot too; how wide an FNV
miss goes was not read. Spread: both games set fWeaponConditionSpread1-9 to 0
and FNV's own factor on Spread (0x8b0dd0) is 0 for every actor, so Min Spread
is right for both, as `NpcSway` uses ([D8](#d8))

### <a id="d75"></a>D75: Limb healing and bleedout

**Issue:** [#74](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/74)

**Case:** none yet (cripple a limb; down an essential NPC)

**What differs:** No Pip-Boy limb healing: FNV spends a stimpak on a chosen
limb, ours has no counterpart (the stimpak heals no limbs, as FNV's). An
essential NPC stays down 20 s in bleedout in FO4, FNV 10 s with a fall; the
intent matches

**Evidence:** chems and injury pages (mechanics branch)

**Area:** healing

**Status on 2026-12-13:** **Bleedout, round 2 (2026-12-13):** Trudy went down,
was still down after 5 s and up at the next look about 5 s later, so sooner
than FO4's 20 s. The checks failed only because the tool could not read the
console's reply (fixed).

Before that: **Limbs pass in game (2026-12-13, `13_healing` and New Vegas's
`04_healing`):** a stimpak gives a crippled limb about 3, and outside Hardcore
the Doctor's Bag mends every limb. The 10 s bleedout is not checked.

Built: FNV's no-part limb rule (a stimpak heals each limb 10 % of its
magnitude; the Doctor's Bag and Hydra no longer heal every limb in full), and
both FO4 essential timers carry fEssentialDeathTime 10 s ([limb
healing](../reference/fallout_injury.md#limb-healing),
[essential](../reference/fallout_injury.md#essential-ours)). No limb picker:
FO4 has none

### <a id="d76"></a>D76: Leveled locks and lock XP

**Finished: no difference**

**Case:** none yet (pick a lock and hack a terminal at each tier; FO3 leveled
locks)

**What differs:** Locks and terminals pay FO4's XP: 5–20 for a lock against
FNV's 20–60, and hacking XP is FO4's. Fallout 3's 33 leveled locks get harder
1.5× faster in ours: Fallout3.exe truncates fLeveledLockMult 1.5 to 1 (level +
player level), FO4 uses × 1.5 (no ESM sets it)

**Evidence:** lock and ownership pages (mechanics branch)

**Area:** locks

**Status on 2026-12-13:** no difference (2026-12-09): FO3, FNV and FO4 all
compute level + (int)fLeveledLockMult × level, capped at 99 (Fallout4.exe
0x2a35da truncates, Fallout3.exe 0x5e9af0, FNV extradataobjects.cpp:248), 1.5
in all three and no ESM sets it, so nothing is written ([carried
settings](fo4_combat_feel.md#carried-settings)). Lock XP: [D21](#d21)

**Mechanism and levers:** Lever: fLeveledLockMult 1.0 in an FO3 plugin's GMSTs;
lock skill and pickpocket: [D21](#d21)

### <a id="d77"></a>D77: Message boxes in scripts an add-on overrides

**Finished: passes in game**

**Case:** run, 2026-12-05: FNV story, vcg04_leave_goodsprings

**What differs:** Leaving Goodsprings, "Finished - Travel Onward" doesn't stop
VCG04 (the original passes). Old World Blues overrides `VCG04ActivatorScript`,
and its copy read every button as −1: a DLC script showing its master's
buttoned MESG was planned as no button box. 21 such sites in 7 DLCs (traps,
workbenches, Broken Steel's MQA panel vial choice)

**Evidence:**
`temp/test_queue/2026-12-05_111048/nv_story/logs/evidence/results.json`;
`FALLOUTNV_VCG04ActivatorScript.psc` in OWB's script stage (`Button = -1`)

**Area:** scripts: message boxes

**Status on 2026-12-13:** fixed: `vcg04_leave_goodsprings` passed, VCG04
stopped (`temp/test_queue/2026-12-07_wide2/nv_story/`)

**Mechanism and levers:** The plan reads the masters' MESGs ([master
mirrors](fo4_pipeline.md#master-mirrors))

### <a id="d78"></a>D78: Some talks open with no choices

**Issue:** [#75](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/75)

**Case:** run, 2026-12-06: `fo3_opening/03_cg02` `cg02_mrs_palmer`,
`cg02_amata`

**What differs:** A scene's player choice sometimes never shows: the talk
opens, but the dialogue menu stays empty for 100+ s. Mrs. Palmer: 3 of 9 runs
with the bystander freeze on, 0 of 7 with it off; Amata: 1 freeze-off run. With
the menu logging on (palmer_trace_10), her scene FNV_Shared_Scene2142 reaches
its Player Dialogue action, which waits for an option, and the game calls the
menu's `SetButtonText` for buttons 0–3 132 times, in bursts about 117 ms apart,
but never `ShowButtonHelp`. Our menu builds its list only in `ShowButtonHelp`,
so nothing is listed; in passing runs `ShowButtonHelp` follows the button texts
within milliseconds.

Console state (`IsTalking`, `IsInDialogueWithPlayer`, AI procedure, chat quest)
matches passing runs. `ShowButtonHelp` is sent from `FUN_140b157c0` (a handler
whose event flag picks Show or Hide), whose event source is not yet found

**Evidence:** `temp/test_queue/2026-12-06_palmer_trace2/palmer_trace_10/`,
`temp/test_queue/2026-12-06_palmer_probe*/`,
`temp/test_queue/2026-12-06_palmer_nofreeze/palmer_nofreeze_1/`

**Area:** dialogue menu (Cleanroom)

**Status on 2026-12-13:** built (`cleanroom_ui` aef5bd6). Cause found
2026-12-12: FO4's topic manager (0xBAF9C0) turns the dialogue menu off while
the player looks away from the speaker: no `ShowButtonHelp`, and the normal
controls back, so the Tab that left our fallback list also opened the Pip-Boy,
which paused the game with the talk still up. Fixed in `cleanroom_ui`'s working
tree: the DLL keeps the menu on through our talks, greeting included
(`looking-away` in that repo's swf_framework page). Laptop: Tab 2 s into the
greeting and with the list up, looking at the sky, 10 talks, 0 Pip-Boys
(before: 1 of the 1 such talk that opened).

Shipped with the 2026-12-12 build (`cleanroom_ui` c10bc93, pinned), not played
by hand.

Round 1 (2026-12-13): `cg02_amata` and `cg02_mrs_palmer` passed, and no
CleanroomUI.log of the round loads the Pip-Boy movie.

Still open: 7 talks in `fo3_story` and 9 in `fo3_side` found an empty list (`no
option ... in []`), not checked against the menu log

**Mechanism and levers:** Next: what sends the event `FUN_140b157c0` handles,
and whether the menu can build its list from `SetButtonText` alone ([D25](#d25)
has the freeze history). Every run with the stall (2026-12-05 to 2026-12-07
00:50) had a harness bug: `fo4_story_cases` built `Run` by position after a
`strayed` field went in before `speed`, so each `until` sent `sgtm` with the
run's deadline (about 1.8e9) and no checkpoint was saved. Fixed 2026-12-07;
measure the stall again before reading more into it. Candidates in the FO3
story sweep: 14 talks end with an empty list (`no option ... in []`) in both
the 2026-12-04 and 2026-12-07 runs (MQ02 Three Dog, MQ04 Roger Rockwell, MQ05
Dad and Doctor Li, MQ07 Sammy and Squirrel;
`temp/test_queue/2026-12-07_wide2/fo3_story/run.log`), not yet checked against
the menu log.

The fallbacks' time out of dialogue can run out CG02SCRIPT's own failsafe
(`CG02FailsafeTimer`, 60 s from the cake at 16, sets 35 without all presents):
run fo3c, 2026-12-07, went to the intercom before Amata's second talk and
Stanley, so `03_cg02` now skips those once CG02 is at 35, as FO3 does for a
slow player. Run fo3d (2026-12-07) shows a second form: Mrs. Palmer's talk
listed nothing for 60 s, then closed by itself without the sweetroll (20 not
set). With the freeze off (`bFreezeBystanders=0`, nofreeze_opening_1,
2026-12-08)

Stanley's talk (`cg02_stanley`) listed no option in 60 s, and the menu log has
no list or pick after Amata's at 04:49:21, so D78 happens without the freeze
too

### <a id="d79"></a>D79: Dad stuck in CG01's playpen

**Finished: passes in game**

**Case:** `fo3_opening/02_cg01` `cg01_playpen`: 7 of 37 runs, 2026-12-04 to
2026-12-07

**What differs:** Dad doesn't finish his walk out of the playpen. Stage 14
switches him to `CG01DadCloseGate` (travel to 0457C2, its end sets 16); he says
0001F3DE, moves about 80 units (-2601,-5426 to -2674,-5456) and stands there,
the player 44 units off with controls disabled (stage 12), so CG01 stays at 14.
In passing runs he walks through `CG01ExitCribTrigger` and the package ends.
Passing runs take 113–124 s before and after the speed bug of [D78](#d78), so
it is not the speed. Once the speed bug was fixed it stalled in 2 of 2 runs
(`2026-12-07_wide2`, `2026-12-07_wide3`); moving Dad to 0457C2 ended the
package, and CG01 went on to 100

**Evidence:**
`temp/test_queue/2026-12-07_wide2/fo3_opening/logs/evidence/game_1/`; a pass:
`temp/test_queue/2026-12-06_palmer_trace/palmer_trace_6/`

**Area:** AI: travel packages

**Status on 2026-12-13:** fixed: `cg01_playpen` passed (2026-12-08 evening,
`fo3_opening`) with F3NV.dll's fix
(`fo4_runtime/fo4_condition/player_scale.cpp`): Dad's only way out bends round
a corner where the player stops at stage 12, and FO4 builds an adult human's
collision at a fixed 1.0 whatever its scale (0xCBFF05 in 0xCBFDB0, ID 2230823;
others get the ref's scale, 0x4FF850), so the 0.4 toddler blocks him. FO3 sizes
every actor's collision by its scale. The hook gives the player its reference
scale while it isn't 100%. FO4's SetScale already rebuilds the controller
(ResetHavokPhysics → InitHavok).

Log: `player collision scale hooked`.

Earlier: the case sets it aside (`check`) and moves Dad to 0457C2 so the run
goes on

**Mechanism and levers:** Next: whether the player's body blocks his path out
of the playpen, and what FO3 does there

### <a id="d80"></a>D80: Dad's missing speech in CG03

**Finished: passes in game**

**Case:** `fo3_opening/04_cg03` `cg03_dad`: 2 of 2 runs since 2026-12-06
(passed 2026-12-03)

**What differs:** Dad never gives his CG03 speech, so CG03 stays at 5. Stage 5
enables him and sets his `doTalk` 1 and `timer` 5;
`FALLOUT3_CG03DadScript.OnTimer` should count the timer down and call
`SayWhenFree(CG03DadSpeech)`. On 2026-12-03 the trace shows that Say asked and
started (`temp/laptop_logs/fo4_fo3_run2/`); now it is never asked, while Dad
plays `initiateStart` every 26 s. The timer's own gates (`SafeGameModeGate`,
`InMenuMode`, `PlayerIsInDialogue`, the 60 s pass guard) are the candidates,
with the 2026-12-06 commits bd029b39, a5fb186f and 24fa9165 the window

**Evidence:**
`temp/test_queue/2026-12-07_wide3/fo3_opening/logs/evidence/game_1/`,
`temp/test_queue/2026-12-06_thaw/thaw_opening_3/`

**Area:** scripts: actor timers

**Status on 2026-12-13:** fixed: `cg03_dad` passed (2026-12-08 evening,
`fo3_opening`). FO4's `Enable()` waits for 3D, and `RadioVault101REF` (base:
Fallout4.esm's model-less `RadioTransmitter`) has none. Since a5fb186f it sits
in the player's loaded cell, so the wait never ends (the 12-03 pass had it in
an unloaded cell, PA `to player -2147483648`; the failing runs `to player
9547`). The radio *is* the common factor: CG04 stage 0 enables it too. FO3/FNV
`enable` now converts to `EnableNoWait()`, as is FO3's (765 calls in
Fallout3.esm, 1,957 in FalloutNV.esm), and `SetBroadcastState` too.

The playgroup and PlaySound3D guards wait out a load under way
(`TES4Polyfill.Has3D`, [unloaded sound](fo4_pipeline.md#unloaded-sound)).

Earlier: the case sets it aside, moves the player to CG03StartMarkerREF
(01D73B) and sets stage 10 so the run goes on

**Mechanism and levers:** Run fo3e (2026-12-07) moves it earlier: CG03's stage
5 fragment never ends, so stage 0's `player.moveto CG03StartMarkerREF` (after
its `setstage CG03 5`) never runs and CG02's stage 100 never returns either (no
`stage` trace for CG02 100, CG03 0 or 5; the CG03 pass stays `held: stage` 61
s). The player stays at the photo spot, 5,245 units from Amata's trigger, and
stage 5's `CG03DadREF.doTalk = 1` (Dad's speech) is never reached. Stage 5
stops before its AddItem trace; `CG03DadREF.Enable()` finished (his 3D loaded
at 1627.589), so the next call, `RadioVault101REF.Enable()`, is the lead: FO4's
`Enable` is latent until the 3D loads, the station's base copies Fallout4.esm's
`RadioTransmitter` (no model, zero bounds), and since a5fb186f (2026-12-06) a
local station stays in its own, loaded cell.

FO3's `enable` doesn't wait, so `EnableNoWait`/`DisableNoWait` would be the
faithful conversion. Not yet built or confirmed. Run fo3g (2026-12-07) shows
the same in CG04: CG03 100 starts it at 11:42:09, its stage 0 fragment never
reaches its timers, the bink or its two `MoveTo`s, and the Holdens it enables
after `CG04ActorMarker.Enable()` (an XMarker, base 0x3B, no 3D) never load, so
stage 0 stops at that first Enable or the Holdens'. The radio is not the common
factor. A latent Enable on a ref that never loads 3D doesn't explain it alone
either: vanilla FO4 calls `<marker>.Enable()` in 117 scripts
(`references/fo4_scripts/Base`).

What CG02 100 and CG03 100 share, and CG01 100 (whose CG02 start works) lacks,
is `player.RemoveAllItems` and `AddItem` just before setting the next quest's
stage 0; another lead. The `05_cg04` case does the rest of stage 0 by console
(enables, moves, stages 2 and 3).

Next: a trace around each Enable in the two fragments, then decide the NoWait
conversion

### <a id="d81"></a>D81: E presses that find nobody

**Issue:** [#76](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/76)

**Case:** `zz_fo3_story`, run fo3story 2026-12-07, from the `cg04_exit` save
fo3h made

**What differs:** The player's E finds nothing: `talk` reads `crosshair: None '
'` on 96 of 143 presses, from the first talk on (Confessor Cromwell, 55 units
off), against 18 of 146 in run wide2 (2026-12-07) from the older `cg04_exit`
save. "No dialogue menu" talks rose from 21 to 36, "the dialogue menu stayed
open" fell from 11 to 2 (`leave_other`); the run's total holds (218 of 862
checks failed, against 217-219)

**Evidence:** `temp/test_queue/2026-12-07_fo3story/fo3_story/logs/run.log`,
`temp/fo3story_diff.txt`

**Area:** save, from [D80](#d80)

**Status on 2026-12-13:** **The lock is gone with a fresh save (2026-12-13):**
on the `cg04_exit` save of this build, `fo3_story` had `crosshair: None` on 22
of 141 presses (124 of 146 in the run before), and the misses are spread over
the quests, not in one block.

Open: `fo3_side` missed 108 of 300, most in MS03 (14 of 71), FreeformDC (14 of
15), MS01 (13 of 25) and MS02 (12 of 32); some of those people were dead or
disabled, the rest are not sorted

**Mechanism and levers:** **A controls lock the save carries.** Run overnight
2026-12-07 (same save): every E press reads `None` from the first talk through
MQ05 stage 75, then `Activate` from MQ05 stage 85 to the end (a few misses
after), so it is one state, not random misses. The first press that works
follows `setstage FNV_MQ05 80`, whose fragment is the run's first
`TES4PlayerControls.Enable(...)`, lifting the shared input layer
(`F3NV_PlayerControls`). In the opening, CG03 stage 100 and CG04 stage 0
disable movement, fighting, camera, sneaking and journal on that layer
(activate stays on) and CG04 stage 4 enables them; with CG04 stage 0's fragment
hung (D80) and the stages forced by the case fallbacks, a Disable outlasting
stage 4's Enable leaves the layer locked in `cg04_exit`.

That Fallout 4 hides the crosshair while fighting is disabled is inferred, not
checked. The fix is D80's; a harness release (calling the layer's Enable after
load) would hide it. Confirmed 2026-12-09: the layer also disables fighting, so
in that save no FO3 shot or swing hits ([D84](#d84)). The cases that test
something else (`zz_crime`, `zz_mechanics/10_no_stagger`) now run `cqf
F3NV_PlayerControls "F3NV_PlayerControls.Enable" 1 1 1 1 1 1 1 1` after the
load, and with it the shot hit and E took the whiskey. The save itself is still
the old one: the 2026-12-09 opening (with D80's fix) failed at `cg04_exit` and
so made no new `cg04_exit` save.

That failure (12-08 and 12-09) was not a flake: after Amata's goodbye the
guards killed the player, who arrived with 38 and 0.5 health; Fallout 4
reloaded the Vault101a entry autosave (CG04 stage 120) and the walk stuck at
the closed `CG04SecretDoorREF`. The case now adds 1000 health for the walk and
takes it off before the save ([cg04-exit](fo4_story_tests.md#cg04-exit)), not
yet run. A fresh save also needs `cg03_butch` to pass (the dialogue menu stayed
open at its `bye` in both runs): no checkpoint is made after a failed case.

`cg03_butch` failed only on a lost Speech roll: Butch's failure line took 5 s
of `bye`'s 6, and a short follow-on talk reopened the menu after Tab had closed
it. Harness fixed: `bye` waits while the menu lists nothing ([bye
waits](fo4_story_tests.md#bye-waits)), not yet run.

**Confirmed 2026-12-11 (batch 10b, with `Disable`/`Enable` traced): the layer
state is in the save.** No script disabled the layer in fo3_story's session
before MQ09; MQ05 stage 80's `Enable` cleared it, and a game load two minutes
later (a death reload) brought the old state back, with no `Disable` at that
load ([travels in the saves](fo4_story_tests.md#stuck-controls)). The current
build's opening disables only from FO3's stages and re-enables each. Waiting on
a new `cg04_exit` save from batch 11c; until then `fo3_story` is skipped rather
than run on the old save ([after needs its
saves](fo4_story_tests.md#after-needs-its-saves))

### <a id="d82"></a>D82: Walks get stuck in Vault 101

**Issue:** [#77](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/77)

**Case:** `fo3_opening/03_cg02` `cg02_jonas`, runs overnight and fo3retry
2026-12-07 (same Fallout3.esm build that passed in fo3h)

**What differs:** The walk from the party room to Jonas on the Reactor Level
sticks twice the same way: the engine's path (`PathToReference`) from (1468,
-9790) stops after about 70 units at (1523, -9837), the strafes and two
re-paths too; `cg02_bb_gun` and `cg02_targets` then fail because the relaunch
skips the walk. In fo3h the talk with Beatrice ended with the player at (1595,
-9859) and the path ran east through (1914, -9889) down to the reactor. No FO3
add-on overrides the cell (FNV_Vault101d, `028138`)

**Evidence:** `temp/test_queue/2026-12-07_overnight/fo3_opening/run.log`,
`temp/test_queue/2026-12-07_fo3retry/fo3_opening_from_jonas/run.log`

**Area:** navmesh or harness

**Status on 2026-12-13:** open, for further investigation

**Mechanism and levers:** Not known. Where the player stands after Beatrice's
talk decides it; a navmesh gap at that spot (behind a table) is a guess.

Next: in game from `f3nvtest_cg02_beatrice_male`, the player's navmesh triangle
and what blocks the step east. More stuck walks in Vault 101, runs nofreeze
2026-12-08 (`temp/test_queue/2026-12-08_nofreeze/`): `cg03_brotch` stuck 2788
units from Brotch at (1976, -9846), beside this spot; `cg04_control_pod` and
`cg04_exit` both stuck at (3368, -7684), 10217 and 17537 units from their
targets. The 12-08/12-09 `cg04_exit` sticks (2,436 units at 10210, 5192) are
not navmesh: the player died and the reload left it behind a closed door
([cg04-exit](fo4_story_tests.md#cg04-exit))

### <a id="d83"></a>D83: Crash at a teleport (graphics buffers)

**Issue:** [#66](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/66)

**Case:** `zz_fnv_story/q_02_VMQ02` stage 2, run nvretry 2026-12-07

**What differs:** The game crashed on `player.moveto {FalloutNV.esm:00131F98}`
(the Strip teleport), 17.5 min after launch: an access violation on the render
thread, not the Scaleform one of [D25](#d25). `BSD3DResourceCreator::Flush` →
`ReleaseBufferRequested` → `D3DBufferHeap::DeallocateBlock` →
`BSTLocklessQueue<ResourceToEscalatePriority>::Next` wrote through a bad
pointer (r8 0x39E4). Private memory was 5.2 GB, GPU memory 0.89 of 3.29 GB.
VMQ02 passed in 2 of 4 runs; the other failure (wide2) was the D25 crash

**Evidence:**
`temp/test_queue/2026-12-07_nvretry/nv_story_from_bottles/run.log`, crash log
`crash-2026-12-07-23-34-21.log` (laptop `evidence/game_1`)

**Area:** engine: renderer

**Status on 2026-12-13:** Round 2 (2026-12-13): ten teleports to the Point
Lookout spot (0101205F) passed with no crash or freeze. New Vegas's ten did not
run: the case skipped loading the cell first (corrected).

Before that: open; same cause and fix as [D65](#d65), built. The teleport to
00131F98 passed once in round 1 (2026-12-13); the Point Lookout one was not
reached ([D89](#d89)). Three emulator crashes were at 0x1854AD4, the 2026-12-12
Point Lookout log's address; the 12-07 log's 0x1854CC0 (same function) did not
come up.

Correction: 00131F98 is not the Strip but WastelandNV cell 23,9, about 21,900
units from bad tile 28,12; 0101205F is 247 units from a bad Point Lookout tile.
Retest both teleports several times each

**Mechanism and levers:** Not known; 2 crashes, the second on 2026-12-12 in
Point Lookout (`DLC04MQ02` stage 150, `player.moveto
{PointLookout.esm:0101205F}`, 7.4 min after launch, private memory 5.1 GB, GPU
0.78 of 3.29 GB). Batch 15 the same day stopped at that same teleport, but as a
hang: the main thread answered nothing more and no crash log was written;
whether it is the same fault is not known. A freed vertex or index buffer still
queued for a priority bump, during the big cell change.

Next: whether a converted mesh near 00131F98 is unloaded while still streaming,
if it recurs at the same teleport

### <a id="d84"></a>D84: Shots that miss in the tests

**Finished: fixed in the test tools**

**Case:** `fnv_goodsprings/01_vcg02` `vcg02_bottles`, 4 of 9 runs 2026-12-04 to
12-07

**What differs:** `shoot` gets 0 hits in 6 shots on a sarsaparilla bottle
(10A209 three times, 10A208 once); the geckos and Trudy cases after it fail as
consequences. The player stands where passing runs stand (about (-68230, 4988),
60–70 units from the bottles), so it isn't the distance. The failure shot
(`2026-12-07_wide/nv_goodsprings/logs/evidence/game_2/shot.png`) shows the
varmint rifle drawn but the view pitched up at the sky, the fence and bottles
low on the left: the last shot's view, which aims above the bottle by turns
(see below)

**Evidence:** `temp/test_queue/2026-12-07_overnight/nv_story/run.log`,
`2026-12-07_wide`, `2026-12-05_092040`, `2026-12-04_220212`,
`2026-12-08_bottles/nv_bottles`

**Area:** harness: shooting from the hip

**Status on 2026-12-13:** FO3 attacks solved (2026-12-09): the cause was the
save, not the aim. The `cg04_exit` save carries the opening's controls layer
with fighting disabled ([D81](#d81)); with `F3NV_PlayerControls.Enable` called
after the load, the assault case's first shot hit
(`temp/test_queue/2026-12-09_074418`).

Before that: no FO3 `shoot` or `swing` had landed since 12-07. In the crime
case a DLC start box was up during the shots; in the swing case the aim rose
past ±80° and the weapon was drawn only once. The harness now waits for a box
to close, draws the weapon before every attack, aims at fixed shares of the
target's height and logs `IsWeaponOut` ([moves](fo4_story_tests.md#cases)); if
FO3 attacks still miss with the weapon out, the converted FO3 weapon copies are
next. FNV: fixed in the harness: 2 of 2 runs passed (2026-12-08 sights), each
bottle within 70 units hit by its first sighted shot.

The next case, `vcg02_trudy`, failed twice (2026-12-08) for another harness
reason, not D78: its `talk` pressed E while Sunny's package was still
DialogueSneakStart, so she repeated 0010A1ED. Her own greeting
(DialogueSneakEnd, 0010A1EE) then listed both choices (00:42:10, 01:24:00), and
the harness's next E, still trying to talk, picked "Sure, I'll come with you"
(`event Activate`, `picked 0` in CleanroomDialogue.log), so she left for the
other wells. The case now waits for her greeting (`menu 120`) and never presses
E: 2 of 2 runs passed bottles to `vcg04_leave_goodsprings`
(`temp/test_queue/2026-12-08_trudy/`)

**Mechanism and levers:** With each shot logged (2026-12-08): the aim is right
(eye 8471, bottle 10A208 8437–8467 at 58 units, pitch 18° to its middle, then
above and below), every click fires (6 `WeaponFire`, 5.56mm 27 → 22) and none
hits. The miss is the cone: `gun_spread.py` gives the gun FNV's spread, which
from the hip at the start's Guns skill is too wide for an 8-unit bottle at that
range, as in FNV. A player aims down the sights (FNV's S 0.3 → 0.1). `shoot`
now holds right mouse `SIGHTS_SECONDS` before each click (`sighted_shot`)

### <a id="d85"></a>D85: Freeze in Lanius's tent

**Issue:** [#66](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/66)

**Case:** `zz_fnv_story` VMQ02, the route's fallback `player.moveto` to Legate
Lanius, run 2026-12-08 (`temp/test_queue/2026-12-08_184156` nv_story)

**What differs:** The game stopped answering right after the `moveto` into
Lanius's tent, with no crash log. The cell loaded normally: the guards and
Lanius loaded, Lanius equipped his sword, and the Speaking Guard's `SayTo` of
`VHDLegateGuardAnnouncesArrival` was asked but never started (in passing runs
it starts 1.4 s later). The same step passed in 3 earlier runs (12-05,
12-07_wide3, 12-08_wide), each after the same failed Caesar talk

**Evidence:** the run's Papyrus log

**Area:** engine freeze

**Status on 2026-12-13:** open, seen once; round 1 (2026-12-13) made the same
move and Lanius's talk ran, without a freeze; very likely the [D65](#d65)
fault, not proven (another session, 2026-12-12): the run had passed WastelandNV
23,9, near two bad tiles, and froze between two interiors, when many buffers
are freed; seven other runs made the same move. After the tile rebuild, repeat
nv_story; on `ThyMrMan/Found-Difs` a game that stops answering leaves its
threads in `hang.txt`: a busy one in Fallout4.exe+1853050 to +1855200 means
this fault

**Mechanism and levers:** Ruled out: the tent scripts (none loops or blocks),
Automatron's `CheckForMQStart` (runs on every cell change), F3NV.dll's player
collision scale hook (patch site 0xCBFF05 disassembled, registers safe) and
pickup hook (only on a pickup). Next, if it recurs: take a dump of the hung
process

### <a id="d86"></a>D86: Jericho skips his line after a lost challenge

**Issue:** [#78](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/78)

**Case:** `fo3_opening/04_cg03` `cg03_butch`, run 2026-12-09

**What differs:** After a lost FO3 Speech challenge, our talk goes back to the
NPC's topic list; FO3 most likely goes back to the challenge's own choices,
without a Say Once challenge

**Evidence:**
`temp/test_queue/2026-12-09_032433/fo3_opening/logs/evidence/game_1/CleanroomDialogue.log`;
FalloutNV.exe `CheckTopicInfoChance` (0x83e850) marks the challenge a refusal
and drops a Say Once challenge from the current list; the TTW recording saw the
challenge leave the list

**Area:** dialogue: speech challenges (`conversation.with_failures`, `_next`)

**Status on 2026-12-13:** **Half confirmed (2026-12-13,
`07_speech_challenge`):** after the loss the menu that offered the challenge
came back without it, and "Never mind..." could be picked.

Jericho does answer it (2026-12-14, `fo3_mechanics` of `2026-12-14_154505`):
CleanroomDialogue.log has his slot answering "Never mind..." and him talking for
about 2 s, then the topic list. The check failed because his line (0001E085) has
no script and so writes no trace; it now checks the list that follows.

The change: a lost FO3 challenge whose failure line has no Follow Ups, Choices
or Goodbye goes back to the menu that offered it, the Say Once challenge gone;
a topic's first menu keeps the shared answer topic, each other offering menu
gets its own (`DIAL answer <topic> from <menu>`, new keys, no FormID drift).
Fallout3.esm: 199 challenges now return to a Choices menu instead of the topic
list; 117 new answer topics, about 709 INFO copies. Case
`zz_mechanics/07_speech_challenge` checks the menu after the loss ([after the
roll](../reference/fallout_dialogue_checks.md#after-the-roll)).

2026-12-12: its failures in the fo3_mechanics runs `2026-12-09_200138`,
`2026-12-10_183103` and `2026-12-11_071438` don't count: `water_rads` had left
AI detection off until `skill_book` in all three
([detection](fo4_story_tests.md#detection))

**Mechanism and levers:** Our failure copies follow the line's next step, which
is the topic list

### <a id="d87"></a>D87: Fights between others no longer pull in the victim's friends

**Issue:** [#79](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/79)

**Case:** `fo3_opening/05_cg04` `cg04_butch`, batch 11c 2026-12-11 (passed
2026-12-08)

**What differs:** Butch never force greets after stage 18: the radroaches stage
18 enables bite Ellen 1.7 s after the trigger, and 0.4 s later Butch draws his
weapon on one 814 units off and stays in that fight. When his greet starts
first (12-08, 2.3 s) it runs. FO3's Butch helps nobody (Assistance 0), is
unaggressive (Aggression 0) and foolhardy (Confidence 4); our AIDT is the same
(`00 04 05 02 00 00`)

**Evidence:** `temp/test_queue/2026-12-11_150427/fo3_opening/logs/Documents/My
Games/Fallout4/Logs/Script/Papyrus.2.log` (1675.8 to 1680); a pass:
`temp/test_queue/2026-12-08_195126/` Papyrus.1.log

**Area:** AI: combat assistance

**Status on 2026-12-13:** cause found by another session, fixed in F3NV.dll
(`crime.cpp`). `cg04_butch` passed once (2026-12-13): Butch's greet opened by
itself within 20 s, before the case cleared the radroaches. One pass; it also
passed once before the fix.

Cause: FO4 makes a crime of any actor's hit on a person not hostile to it and
calls in every member of the victim's crime faction within 4000 units, whatever
their Assistance (0xc6dab0, 0xd29880); Ellen and Butch have shared one since
the NPC CRIF of 2026-12-09. In FO3/FNV only the player commits crimes, and now
here too for converted people ([player crimes](fo4_pipeline.md#player-crimes)).
Not tested: a run with only the CRIF removed. Check: `cg04_butch` and
`zz_crime/02_assault`

**Mechanism and levers:** Not known what brings a helps-nobody actor into a
fight on his family's attacker; no converted script starts it (the radroaches'
`StartCombat` goes through `ForceCombatNow`, which rallies allies only on the
player). Candidates: stage 18's `SetAlly CG04ButchFamilyFaction PlayerFaction`,
or a Fallout 4 rule outside Assistance. The case sets the greet aside and kills
the radroaches
([cg04-butch-fights](fo4_opening_progression_plan.md#cg04-butch-fights))

### <a id="d88"></a>D88: People who should be alive are not corpses

**Issue:** [#80](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/80)

**Case:** `zz_fo3_side` MS01, batches 13 to 15 (2026-12-11 and 12-12)

**What differs:** Living people are corpses from the start: Shorty (Big Town),
Mother Maya, Sister, The Pitt's arena fighters, ED-E, Fisto, Old World Blues'
robots; 149 placed actors over FO3, FNV and their DLC. Shorty's talk finds
nobody, and Dusty and Flash greet as if the captives died. 19 corpses stood
alive instead

**Evidence:** `GetDead` asked of Fallout 3 and New Vegas themselves,
`temp/test_queue/2026-12-12_163822` and `2026-12-12_164946`

**Area:** records: placed actors

**Status on 2026-12-13:** built. MS01 of 2026-12-13: Shorty and Red are alive.
Shorty talked; Red followed the player, then died fighting a radroach before
the talk the test wanted. The Pitt's fighters, ED-E, Fisto and Old World Blues'
robots are not checked

**Mechanism and levers:** Our rule read a record flag; the games load an actor
dead by base health 0 ([starts
dead](../commentary/record_convert_actors.md#fallout-starts-dead))

### <a id="d89"></a>D89: Crash when one of our menus opens

**Issue:** [#81](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/81)

**Case:** `zz_fnv_story` VMQTops stage 5, `cow FNV_TheStripWorldNew 0 0`, run
2026-12-13 (F3NV.dll 12, the 2026-12-12 build)

**What differs:** The game crashed as the Strip finished loading, at the moment
our level-up menu opened: an access violation at Fallout4.exe+1AE029A
(Scaleform `GFx::Value` code), no Addictol crash log, only a Windows dump. Not
the [D65](#d65) fault: that one is in the buffer heap (+1853050 to +1855200)

**Evidence:** `temp/test_queue/2026-12-13_011347/nv_story/run.log`; the dump
`temp/r1_crash/Fallout4.exe.15424.dmp`

**Area:** our menus (level-up; the casino and recipe menus do the same)

**Status on 2026-12-13:** **Fixed in code 2026-12-13, DLL and scripts built
2026-12-13, not proved in play:** CleanroomUI.dll (framework 18) has
`CRUI_Framework.Invoke` and `Set`, which run the call in an F4SE UI task, on
the thread and at the point where no menu is advancing; `CRUI_LevelUp`,
`F3NV_Casino` and `F3NV_RecipeMenu` use them in place of F4SE's `UI.Invoke` and
`UI.Set` (Cleanroom d923a63, our 97e696ee, merged into `fo4-testing`). Cause
read from the dump: two threads ran Flash at once. A job thread ran F4SE's
queued `UI.Invoke` (f4se_1_11_240.dll frames under
`GameVM::DispatchPostRenderCalls`), while the UI thread was in
`UI::AdvanceMenus` → `IMenu::AdvanceMovie`.

F4SE's `UI_LatentInvoke` locks only the menu table, not the movie. The last
Papyrus line is `CRUI_LevelUp: open asked`; `menu open`, logged after its
`UI.Invoke("root1.Open")`, never came, so that this call is the one is
inferred.

**Seen twice.** The second came two hours later in Fallout 3:
`zz_fo3_pointlookout` DLC04MQ01 stage 130, right after `moveto
{PointLookout.esm:01008108}`
(`temp/test_queue/2026-12-13_033757/fo3_pointlookout`,
`temp/r1_crash/Fallout4.exe.8136.dmp`): +1CEEEE3, a null read in Scaleform, the
faulting thread entered from f4se_1_11_240.dll, another thread deep in
Scaleform too, and `open asked` again the last line. Both came as the menu
opened just after a teleport; the same steps passed in the earlier runs. The
crash cost that job 10 of its 12 cases

**Mechanism and levers:** Lever: hand the data over on the UI thread (a native
in our DLL that queues the call as an F4SE UI task) for `CRUI_LevelUp`,
`F3NV_Casino` and `F3NV_RecipeMenu`, in place of Papyrus's `UI.Invoke` and
`UI.Set`

### <a id="d90"></a>D90: Crash at a load, in the perk list

**Issue:** [#82](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/82)

**Case:** `zz_fo3_anchorage` DLC02OA1, first load of `f3nvtest_cg04_exit_male`,
run 2026-12-13

**What differs:** The game crashed 1 s after Papyrus wrote "Reverting game...":
an access violation at Fallout4.exe+625779 (`BGSPerk::FindPerkInRanksVisitor`),
no Windows dump, only the Addictol log

**Evidence:**
`temp/test_queue/2026-12-13_033757/fo3_anchorage/logs/evidence/game_1/crash-2026-12-13-07-52-50.log`

**Area:** engine

**Status on 2026-12-13:** **Fixed in code (a71109b0, merged into `fo4-testing`
2026-12-13), F3NV.dll 14 installed in the mod list, plugins built 2026-12-13,
not played (no load crashed in round 2);** seen once (the Anchorage rerun of
2026-12-13 on the old build did not crash). A Fallout 4 fault: `HasPerk` reads
the player's perk list under its lock, but `Actor::Revert` (0xc8cc70) frees the
list and `Actor::LoadGame` (0xc8abd0) fills a new one without it; which of the
two ran is inferred. F3NV.dll 14 (`perk_list.cpp`; it contains 13's dose fix)
empties the player's list pointer under the lock meanwhile, and the sickness
ability tests Rads before the perk.

It can't be made to happen on demand: check F3NV.log for "perk list hidden
during a load: hooked".

**Mechanism and levers:** From the log's call stack: the HUD health meter
(+9FCFDF) walks the player's active effects on a job thread and tests each
effect's conditions (+1087F90); one is `HasPerk` Rad Tolerance (BrokenSteel
0011C1), and the perk rank list it walked held a bad pointer. Inferred: the
load was replacing that list at the same moment. The condition is authored
(BrokenSteel Radiation200: no minor sickness with the perk), on our
always-present ability `FNV_RadiationSickness` (`spike/radiation_sickness.py`),
so every load has the window

### <a id="d91"></a>D91: Fallout 3's distress-signal radios switch off

**Issue:** [#83](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/83)

**Case:** `zz_fo3_spots/04_distress_radio`: signal 01's tower switch starts
`FFRadioSignals01` and enables its transmitter; its ham radio stops both. Failed
all six effect checks in the spots runs of 2026-12-15 and 2026-12-16, because the
player's E reached neither object: the HUD read `None ' '` at both (no prompt, no
name; the same run's chairs read `Activate 'CHAIR'`) and Papyrus logged nothing
from the script. The case `moveto`'d the player onto each: the switch hangs on
the wall 104 units over the floor (z 7752, catwalk 7648), its collision 83 to
125 over the floor, about where a player standing on that spot has the eye (not
measured in game); the ham radio sits
on a table among sandbags and clutter. Since 2026-12-16 the case walks up to
each (`walk ... 64`, as `05_cg04` reaches CG04's switch) and names each prompt.
Not run yet. Neither the `GetIsID` fix below nor the box take-up before E
(35dc50b8) touched this

**What differs:** Fallout 3's nine distress-signal radios
(`FFRadioSignalSCRIPT`): the switch does nothing. The script tests `GetIsID` on
FFHamRadio01 to 09 and FFRadioSignal01 to 09Switch01, and all 18 of those
properties are None in the built plugin

**Evidence:** the converted script and the installed plugin, read by the
Found-Difs session 2026-12-13

**Area:** scripts: base object properties

**Status on 2026-12-13:** **Fixed in code and merged (5bd68524), built
2026-12-13, not played:** a name a script tests with `GetIsID` keeps its base
type for the whole script ([type
binding](../commentary/script_convert.md#script-type-property-binding)). FO4's
`SetOpen` and `GetOpenState` take activators (Fallout4.exe 1.11.240, 0x304ad0),
so the rest of the chain should work (read only). The 2026-12-16 plugin fills
all 18 (VMAD of `FFRadioSignal01Switch01` and `FFHamRadio01`); the converted
meshes keep FO3's collision boxes (`fo4_collision_audit` parts, both meshes)

**Mechanism and levers:** They are bases, but the converter types the
properties as the placed script (`script_type_binds`, a uniquely placed ACTI),
and the FO4 build fills unique placements only for NPCs and creatures. Binding
the placed reference would not fix it: the script compares `GetBaseObject()`.
The store of a tested switch in a variable was what typed it as the placed
script. New Vegas's EuclidTarget, EuclidTargetPointer and vMojaveExpressControl
are empty too and may share the cause (not checked). The same rule had a second
copy: [D92](#d92)

### <a id="d92"></a>D92: The Laser Detonator sets off warheads

**Issue:** [#84](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/84)

**Case:** `zz_nv_spots/01_warhead` (not run yet): 30 Laser Detonator hits on a
warhead in Ulysses' Temple disable it (`NVDLC04WarheadSCRIPT`)

**What differs:** A scripted weapon, armor, item or NPC base named in a script
was typed as its own script and stayed None or never matched: Lonesome Road's
Laser Detonator (`NVDLC04WeapSonicDetonator`) in all 6 warhead scripts, so by
the scripts no warhead could be set off; Mr. House in the laser and plasma
death effect scripts and `MS06Slaver01TEMPLATE` in `MS06SlaverScript`, whose
base tests were never equal; and the book `DLC04FF02Book`, which Point
Lookout's DLC04FF02 did not take away

**Evidence:** the converted scripts, read by the Found-Difs session 2026-12-13;
not seen in play

**Area:** scripts: base object properties

**Status on 2026-12-13:** fixed in code and merged (5bd68524, with
[D91](#d91)), built 2026-12-13, not played. 19 converted scripts change and all
compile (that session's check; Gun Runners' Arsenal and the pre-order packs not
covered).

**Mechanism and levers:** `scro_refs.add_scro_ref` had its own copy of D91's
typing rule without the gate; `resolve_name.record_property_type` is now the
only copy

### <a id="d93"></a>D93: A sleeper cannot be picked, only their bed

**Issue:** [#85](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/85)

**Case:** `zz_fo3_side` MS18 stage 10, run 2026-12-13, and older runs

**What differs:** With a sleeper as the target, the prompt is the bed's, not
the person's: every Activate prompt got while aiming at Reilly was `BED` (8
presses in this run, 30 over all runs), and older runs show the same for Caesar
(`QUEEN SIZED BED`, 10), Uncle Roe (6) and Red (2). If a player can't pick a
sleeper either, they can't be woken by talking to them

**Evidence:** `temp/test_queue/*/*/logs/run.log`, the `E at` lines

**Area:** talks: people in beds

**Status on 2026-12-13:** lead, not proven

**Mechanism and levers:** It may only be the test's aim:
`fo4_story_moves.sight` stops at the first prompt of any object ([tool
faults](fo4_test_round_plan.md#route-tool-faults)). Reilly's coma also keeps
them from talking in the source until they are woken.

Next: aim at a sleeper's head by hand

### <a id="d94"></a>D94: Add-ons run each other's dialogue scripts

**Issue:** [#86](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/86)

**Case:** `zz_fo3_pointlookout` DLC04FF06 stage 50, run 2026-12-13

**What differs:** With several add-ons installed, a dialogue line can run
another add-on's script: its own result (a stage, an item) is lost. Plik's line
01009B42 ran The Pitt's script of that name

**Evidence:** "the script no longer contains that property" in
`temp/test_queue/2026-12-13_174321/fo3_pointlookout`, and a count over the
converted scripts: 87 names shared with different text between Fallout 3
add-ons, 52 between New Vegas ones

**Area:** scripts: names

**Status on 2026-12-13:** **Fixed in code (ae8e9a94, merged into `fo4-testing`
2026-12-13), not built or played:** an add-on's record scripts carry the
add-on's name ([record script names](fo4_fo3_plan.md#record-script-names)); no
FormID moves. Needs the nine story add-ons built again with scripts; the base
games' names do not change

### <a id="d95"></a>D95: Quests without scripts in some new Fallout 3 games

**Issue:** [#87](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/87)

**Case:** Fallout 3 test games started without loading a save; e.g. the
start-up check (`coc QASmoke`) before `zz_fo3_pointlookout`, 2026-12-13. The
run itself loaded a save and was clean

**What differs:** In some new Fallout 3 games a few quests never get their
scripts: "Property … cannot be bound because FNV_FollowersHireFawkes (…) is not
the right type". 14 of 130 logs since 2026-12-04 have it, with 1 to 35 quests
lost (the lost ones lie together in the quest group, a different part each
time); none of New Vegas's 107 (loads included). FollowersHireFawkes,
FreeformTenpenny and DialogueMSMini often go together; `TES4ScriptPackages` is
lost in 4

**Evidence:** `temp/test_queue/2026-12-06_mechanics/fo3_crime` (35),
`2026-12-07_overnight/fo3_opening` (9), `2026-12-13_033757/fo3_crime` (7),
`2026-12-13_174321/fo3_pointlookout` (4)

**Area:** scripts: quest scripts at a new game

**Status on 2026-12-13:** **Fixed in code on `ThyMrMan/Found-Difs` (2926c1b8),
not merged, built or played. The cause is by elimination, not seen happening:**
while plugins load, Fallout 4 attaches scripts on a background thread
(`bBackgroundLoadVMData:General`, on by default); the attach (0x10BAA60) can
skip a script with no log line and tries once. Which check fails there is not
known. The fix writes `FalloutHelpers.ini` with the setting off, which the game
reads for every active plugin as it starts (0xC3D540). Needs the merge, then
Fallout3.esm and FalloutNV.esm (no DLC, no DLL, no FormID moved); load time may
rise a little, not measured.

To confirm: about 30 new Fallout 3 games with no such line (by chance about 1
in 32). Until then: everything those quests' scripts do is dead for that game,
and its saves should be expected to carry it: calls on them fail, such as
`PackageLine()` and `TrinnieDrinks()` on None.

**At a load it is harmless** (a load attaches every script again,
0x10B8EF0)**:** 22 logs show the same errors before "Reverting game…", and none
has the `TES4ScriptPackages` one after it. The tests start their games with
`coc QASmoke`, so an ordinary new game may not do it. A "Cannot call … on a
None object" in a new game may be this: check its log first. Make test saves
only from a game whose log has no such error, other than those for
`DLC04TheBrainNPC` and `RadioGalaxyNewsQuest`, which come every time

## <a id="settings"></a>Settings where Fallout 4's value runs

`py -3.14 -m tools.validate.fo4_settings_diff <export>/Fallout3.esm <Fallout4.esm> <our plugins…>`
compares every numeric GMST the original master sets with Fallout4.esm's and
ours. 2026-12-04, FO3 profile (Fallout3.esm, FalloutHelpers.esl): 71 `FO4
wins`, 266 `exe default`, 1 carried, 146 the same. New Vegas: 76, 297, 1, 144.
Since then carried, fixed in code and not built
([carried settings](fo4_combat_feel.md#carried-settings)): gore, player limb
damage, action points, the level-up base, the fall height formula, carry
weight and trespass warnings. Original → FO4, Fallout 3's values, as measured:

- **NPC chatter:** chance an NPC starts a conversation 25 → 100 (outside and
  in), its timer 30–60 → 45–90 s, interior trigger radius 1000 → 1500;
  comments on the player's actions every 60 → 20 s.
- **Combat barks:** chance to speak on attack 0.01 → 0.6, on a hit 0.01 →
  0.3 (threshold 0.01 → 0.2); attack dialogue gap 30 → 5 s; detection idle
  lines 5–15 → 10–25 s. NPCs in our fights talk far more.
- **Sneak and detection:** light mult 1.4 → 0.33, exterior distance mult 2 →
  1.25, max distance 2500 → 4096, running mult 1.5 → 2, action mult 2 → 1,
  sound line-of-sight mult 0.1 → 0.4. The sneak attack damage bonus 2 → 1
  (FO4 gives it through a perk).
- **Injury and gore:** dismember 50 → 20, explode 75 → 0 (D11), torso explode
  10 → 25, player limb damage 0.5 → 1 (D12).
- **Death and knockback:** death force 20–60 → 4–12, min damage 0.1 → 1
  ([kill push](../reference/fallout_hit_reactions.md#kill-push));
  knockback max 512 → 128; impulse on bodies 0.04 → 0.6 and props 0.1 → 1.
- **Action points:** base 65 → 60, per Agility 2 → 10 (D15); New Vegas also
  its restore rate.
- **Armor and damage:** armor rating base 0.2 → 1 and max 1 → 2.5; unarmed
  damage per point 0.05 → 0.
- **Difficulty and levels:** XP mult on Hard 1.25 → 1 and Very Hard 1.5 → 1;
  leveled actors Easy 0.5 → 0.4, Medium 0.75 → 0.7, Hard 1.25 → 1.
- **XP:** level-up base 150 → 75; a discovered map marker 10 → 20 XP.
- **Pickpocket:** skill base 40 → 20, mults 0.6 → 1 and −0.6 → −0.25, amount
  −0.5 → −0.1, max chance 85 → 90.
- **Aim and V.A.T.S. camera:** auto-aim 3° → 1°, 1800 → 4000 units, screen
  10 → 6 %; V.A.T.S. melee warp 0.32 → 0.685, unarmed 0.27 → 0.8, camera
  distances; New Vegas also its V.A.T.S. spread settings.
- **Falling:** fall height exponent 1.65 → 1.45, fall velocity min 2785 →
  700 (fall damage starts sooner).
- **Mines:** a mine its shooter set can trigger it 1 → 0.
- **Not ours to carry:** Masser and Secunda (Skyrim's moons), the sun's
  extremes, iron-sight depth of field.

The 266 `exe default` settings need FO4's exe defaults read
(`tools/disasm`) before they can be sorted the same way.
