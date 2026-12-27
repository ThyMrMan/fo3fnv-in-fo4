# Experience and leveling: Fallout 3 / New Vegas against Fallout 4

How much XP a level needs, where XP comes from, what a level-up gives
(skill points, perks, Health), when the level-up menu opens, and how NPC
levels scale.

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`), `Fallout4.exe` 1.11.240. Settings are
written **plugin value (exe default)**; FO3's plugin values where they
differ. Fallout3.exe 1.7.0.4 was read only where a row cites it.

## XP per level

**The same formula in both engines** ✔: XP(L) = (L − 1) × iXPBase +
iXPBumpBase × (L − 1)(L − 2) ÷ 2 (FNV `ConvertActorValue` 0x648b50,
`gameplayformulas.cpp:47`; FO4 0x6cecc0).

| | FNV / FO3 | FO4 |
|---|---|---|
| iXPBase | 200 (exe; no plugin sets it) | **200 (1000)** |
| iXPBumpBase | **150 (100)** | **75 (100)** |
| Level 10 | 7,200 XP | 4,500 XP |
| Cap | iMaxCharacterLevel **30 (20)**, XP clamped to the cap (`AddExperience` 0x8d5100, `actor.cpp:31965`); FO3 20, Broken Steel 30; FNV DLCs +5 each ◇ exe logic (no DLC sets the setting) | **none**: no such setting |

## Where XP comes from

| Source | FNV / FO3 | FO4 | Mark |
|---|---|---|---|
| Kill gate | The player's share of the damage dealt > iXPDeathRewardHealthThreshold **40 (75)** % of Health (0x670700) | damage > fXPDeathRewardHealthThreshold **0.25 (0.75)** × Health (0x6cef40) | ✔ |
| Kill reward | By the victim's level in five brackets: NPCs iXPLevelKillNPC 0/1/7/10/13 → iXPRewardKillNPC 0/10/20/30/50 (exe); creatures 1/3/6/9/12 → iXPRewardKillOpponent 1/5/10/25/50 (`experiencepoints.cpp:14`) | the victim race's XP value plus the ACBS XP Value Offset (0x6534b0, two 16-bit fields added), × fDiffMultXP (kills only; the caller 0xca1027), then perk entry 0x52 for the player | ✔ |
| Multipliers | Difficulty fDiffMultXP (FNV all 1.0; FO3 Very Easy 0.5, Easy 0.75, Hard 1.25, Very Hard 1.5, **kill XP only**: Fallout3.exe 0x600ec0, sole caller 0x7e5b01 ✔); perk entry 9 (Swift Learner) | difficulty on kills only (Fallout4.esm 1.0 on every level but True Survival, which keeps the exe's 2.0 ◇ DLC ESMs unread); perk entry 0x52 on kills; **every XP grant** (0xca71b0) × max(1 + 0.03 × Intelligence, 1) (fXPModBase/Mult, 0x6ca090), then perk entry 0x16 | ✔ |
| Map marker | 10 | 20 | ✔ |
| Lockpick | iXPRewardPickLock 20–60 by level | 5–20 | ✔ |
| Hacking, speech checks | By table (`hackingmenu.cpp:4933`, `menutopic.cpp:1302`), speech by INFO difficulty | **speech checks give XP**: challenge 1 or 4 fAVDCharismaXPEasy, 2 Medium, 3 Hard, **15 / 20 / 25 (5 / 10 / 15)**, other types 0 (0x6c8f70, from 0xc96acd), × perk entry 0x79, then the Intelligence multiplier ✔ (◇ which INFO challenge level is which number); hacking: fHackingExperienceBase is never read, source not traced | ✔ |
| Quests | `RewardXP` | `TES4Polyfill.RewardXP` (`Game.RewardPlayerXP`, traced with its script stack) | ✔ |

## A level-up

| Rule | FNV / FO3 | FO4 | Mark |
|---|---|---|---|
| Skill points | floor(10 + min(Int, 10) × 0.5), +1 on even levels with odd Int; perk entry 10 (Educated) (`gameplayformulas.cpp:148`, `levelupmenu.cpp:3893–3897`). FO3 min(Int − 1, 10) × iLevelUpSkillPointsInterval **1 (2)** + Base **11 (7)** = **10 + Int**, no even-level bonus, then entry 10 (Fallout3.exe 0x601b70 ✔) | no skills | ✔ |
| Perks | when level % iLevelsPerPerk 2 == 0 (`levelupmenu.cpp:3899`); FO3 **every level**: no iLevelsPerPerk setting exists and the level-up 0x93c240 has no modulo ✔ | one point per level: levels rise while XP ≥ the next threshold, then perk points + (new level − old level) (0xd80260–0xd80388), no modulo | ✔ |
| Tag skills | +fAVDTagSkillBonus **15 (10)** | — | ✔ |
| Player Health | + fAVDHealthLevelMult **5** (FO3 10) (20) per level | End × 5 + (L − 1) × (2.5 + End × 0.5) (0x6c9e3d) | ✔ |
| Menu | Opens by itself once XP passes the threshold and no menu is open (`PlayerCharacter::Update`, `falloutcharacterprogression.cpp:69, 156`); no sleep needed | no menu opens: UILevelUp plays and a notice flag is set (0xa79720); sLevelUpAvailable repeats every iLevelUpReminder 300 s (0xa79690); the player opens the perk chart ✔ (◇ what stops the reminder) | ✔ |
| NPC level | ACBS PC Level Mult, level × 1000, calc min/max; leveled lists by level difference 0 | the same, plus encounter zones and fLevelScalingMult **1.0 (0.6)** | ✔ settings; ◇ clamp |

## What we convert

| Rule | Ours |
|---|---|
| XP curve | iXPBumpBase carried (`combat_feel.CARRIED`); iXPBase 200 is FO4's own, so it is carried only when a mod changes it (JSawyer: 275) |
| Cap | <a id="cap"></a>`spike/leveling.py`: the skill gates perk's Mod Exp (entry 22, Set Value 0, priority 100) applies while the player's GetLevel ≥ the global `FNV_LevelCap`, so no grant (kills, quests, locks) adds XP at the cap. `F3NV_NewGame.SetLevelCap` sets that global at the start and on every load: the constant global `FNV_MaxCharacterLevel` (iMaxCharacterLevel: FNV 30, FO3 20; Broken Steel's build overrides it with its GMST's 30. Only a DLC whose own GMSTs set iMaxCharacterLevel writes that override, as the GMST itself would: before, every DLC build wrote one with the value it saw, so Zeta, loaded after Broken Steel and with no such GMST, put FO3's 20 back and the cap stayed 20 in game (D18). Of the 16 exports only Fallout3, FalloutNV and BrokenSteel write it now. Broken Steel's was still missing from its 2026-12-09 plugin: `master_overrides` keeps only records the DLC holds, it holds the GMST and not our global, and so dropped the global as "changed by the build alone". `Leveling.write` now adds the global to `builder.held`; fixed in code 2026-12-12, not built) plus `CapRaise` 5 for each of FNV's DeadMoney, HonestHearts, OldWorldBlues, LonesomeRoad installed (`Game.IsPluginInstalled`; the four names FalloutNV.exe `GetDLCIndex` 0x46feb0 knows; +5 each from fallout.wiki ◇, no DLC plugin sets the setting). Not exact: a single grant at cap − 1 that crosses two thresholds still levels past the cap (FNV clamps that XP to XP(cap)) |
| Kill XP | <a id="kill-xp"></a>The skill gates perk's Mod Kill Experience (entry 82, tabs owner and victim, as vanilla's VRWorkshopShared_BlockXP) sets the reward by the victim's level: ten Set Value entries, one per tier (`leveling.kill_tiers`), conditioned on the victim's HasKeyword ActorTypeNPC (person 1, creature 0; the karma rules' test) and GetLevel > the earlier tiers' settings, ≤ its own. FO4 runs the entry only for the player's kills (Fallout4.exe 0xca1052, after its difficulty multiplier; for a companion's, F3NV.dll: [companion kills](#companion-kills)), so the Set Value also drops FO4's difficulty factor: exact for FNV (fDiffMultXP 1.0 on every level), **FO3's 0.5–1.5 by difficulty is lost** (FO4's condition functions have no difficulty test). The gate: fXPDeathRewardHealthThreshold = iXPDeathRewardHealthThreshold / 100 (0.40 both games; `combat_feel.PERCENT_CARRIED`). FO4's Intelligence bonus on every grant is off (fXPModMult 0: XP × (fXPModBase 1 + 0 × Int), 0x6ca090) |
| Other XP | `RewardXP` → `TES4Polyfill.RewardXP` (`Game.RewardPlayerXP`; `command_rows_fallout4.py`); map markers and locks carried settings, hacking FO4's; no speech-check XP |
| Skill points, perks | `F3NV_CharacterRules.TopUp`: 10 + Int × rate (a fraction carries), a perk every `LevelsPerPerk`; rates `character.RATES` FNV (0.5, 2), FO3 (1.0, 1); TagBonus from fAVDTagSkillBonus. Intelligence, and every stat `SetSkillBases` reads, is clamped to 1–10 (`Special`) as FalloutNV.exe's ActorValue::ClampValue 0x66f190 clamps SPECIAL (flags 0x8009) |
| Educated | Entry point 10's Add Value is an ability on the helper value `SkillPointsBonus`, which `TopUp` adds to each level's points (built 2026-12-08, not played; [activate](../fork/fo4_perks.md#activate)); Logan's Loophole's Set Value 0 is left out |
| Health | Player: FNV's per-level mult on fHealthEnduranceOffset, fHealthEnduranceMult 0 (`combat_feel.HEALTH_SETTINGS`); NPCs: FO4's per-level bonus taken off (`actor_data.added_health`) |
| Menu | <a id="menu-at-once"></a>Opens by itself: the Story Manager's IncreaseLevel (SMEN 0016556F, event LEVL) starts `FNV_LevelUpEvent` (`F3NV_LevelUpEvent`), which calls `F3NV_CharacterRules.LevelGained`: TopUp, then our menu once no menu, the Pip-Boy or a conversation is open. FO4's LevelUpMenu (the Pip-Boy's perk chart, the hotkey) still opens ours too (`OpenLevelUp`), with banked points. TopUp claims its levels before calling out, so two rises at once open the menu once. The conversation check sits in `WaitOutOfMenus`, the last wait before the menu opens (FO4's dialogue is not menu mode): in the f3nv-0.28 nv_story run (`temp/test_queue/2026-12-09_134225`) a talk with Sunny began during the 1.4 s the menu took to prepare, after the old check, and the menu opened over it (trace `held ... dialogue True`), so `vcg02_meet_sunny` found no options. `ShowOurs` also calls `CRUI_LevelUp.Register` again right before it listens for the menu and opens it: in the fo3_story run a save loaded while the menu was preparing (its timing went negative), F4SE's menu registration did not survive the load, and `RegisterForMenuOpenCloseEvent` failed with `"cRUI_LevelUp" is not a valid menu name` (17 errors), so that level-up's menu could not open |
| SPECIAL elsewhere | Converted scripts' GetActorValue and FO4 conditions still see SPECIAL above 10 (FO4 has no clamp to set) |

<a id="companion-kills"></a>**Companions' share of a kill (F3NV.dll 11, in
code 2026-12-12, not played; D6).** All three games pay a kill's XP once a
tally of damage kept on the victim reaches the threshold (40 % of Health
here), whoever lands the last blow. They differ in whose damage counts:

| | Adds to the tally | Reward when a companion lands the last blow |
|---|---|---|
| FNV | the player and teammates (FalloutNV.exe 0x9134c0) ✔ | by the victim's level |
| FO3 | the player (Fallout3.exe 0x880230; death 0x7e53d0) ✔ | by the victim's level |
| FO4 | the player (0xcf2f00, called only at 0xc6353a; death 0xca00c0) ✔ | race XP + XP Value Offset: Mod Kill Experience runs only for the player's last blow (0xca1052) ✔ |

- **`abGivePlayerXP` does nothing found**: `SetPlayerTeammate` stores it at
  Actor+0x2D0 bit 27 (0xc9319f), and a scan of the exe for tests of that bit
  finds no reader ◇.
- **No script route**: the kill event names the killer, not who did how much
  damage, so a script would pay twice or not at all.
- **The fix** (`fo4_runtime/fo4_condition/kill_xp.cpp`): a teammate's damage
  to a New Vegas victim is added as the player's (the victim's plugin is
  FalloutNV.esm or has it as a master); for any converted victim the player
  did not finish, the entry runs on the player, so the level's reward is paid.
  FO4's own people keep FO4's rule. Without the DLL it is FO4's rule.
- **Check:** `F3NV.log` says `companions' kill XP: hooked`; in New Vegas a
  companion's unaided kill gives the level's XP, in FO3 none.

## Summary for the run session

1. **XP curve** carried: iXPBumpBase 150, so level 10 needs 7,200 XP.
2. **Level cap** (built 2026-12-09, not played): [cap](#cap), FNV 30 + 5
   per story DLC, FO3 20, Broken Steel 30.
3. **Educated** is carried since 2026-12-08 through `SkillPointsBonus`.
   Intelligence is clamped to 1–10 in the skill points (built 2026-12-09);
   FNV's +1 on even levels with odd Int becomes a carried fraction (the
   same total over two levels).
4. **Kill XP** (built 2026-12-09, not played): [kill XP](#kill-xp). A
   level-8 person: FNV 30; before, the copied body's XP Value Offset (a
   raider body's 5, Fallout4.esm EncRaider01Template) × (1 + 0.03 ×
   Intelligence). A level-1 creature: 1. FO3's difficulty factor on kills
   is not carried. Companions' share: [companion kills](#companion-kills).
5. **The level-up menu opens at once** (built 2026-12-09, not played):
   [menu](#menu-at-once).
6. Map markers (10) and lockpicks (iXPRewardPickLock*) are carried
   settings ([carried settings](../fork/fo4_combat_feel.md#carried-settings)); no speech-check XP.
