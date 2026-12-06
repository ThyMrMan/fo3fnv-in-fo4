# Companion commands, gear and perks: Fallout 3 / New Vegas against ours

What each companion wheel button does in the engine and the scripts, how
companions trade, heal and take perks, and what our build carries. Following,
the teammate flag, the six-follower cap and essential-unless-Hardcore are in
[fallout_followers.md](fallout_followers.md); companion ammo in
[fallout_npc_inventory.md](fallout_npc_inventory.md).

**Marks.** ✔ read in code or data. ◇ inferred. ▫ wiki only. `FalloutNV.exe`
1.4.0.525 (`references/fnv_decomp/src/`). Counts are FalloutNV.esm INFO /
SCPT sites.

## The wheel (FNV)

`CompanionWheelMenu` (`interface/menus/companionwheelmenu.cpp:307–367`): each
button plays a `Followers*` topic whose result script sets the companion's
own script variables, which the follow and wait package conditions read. On
opening it reads `FollowerSwitchAggressive`, following, ranged and `Waiting`
for its toggles (`:644–647`) ✔. FO3 has no wheel: the same topics are plain
dialogue choices, party state in quest `Followers` ✔.

| Button | FNV | Ours | Mark |
|---|---|---|---|
| **Aggressive / Passive** | the menu writes `FollowerSwitchAggressive` (`:2923–2942`); **a passive teammate is hostile only to actors fighting it or the player**, an aggressive one uses its normal hostility (`IsHostileTo` 0x8b06d0, `actor.cpp:74408–74442`); 28 INFO + 25 SCPT | the variable converts; nothing reads it. **FO4 teammates always follow the passive rule**: a teammate not angry with the player is hostile only to a target fighting the player or itself, faction relations and Aggression unread (0xc7b260, `:0xc7b3bc–0xc7b400`; teammate flag Actor+0x2d0 bit 26) | ✔ |
| Wait / Follow | `Waiting` 1 (47 sites) / 0 (77); `VNPCFollowersQuestSCRIPT` dismisses a companion waiting 7 days in another cell | script converts; package conditions via `GetVMScriptVariable` (`say_topics.py`) | ✔ / ◇ in game |
| Near / Far | `IsFollowingLong` / `Default` (13 / 37) | as dialogue choices only | ✔ |
| Ranged / Melee | `CombatStyleRanged` / `Melee` + `SetCombatStyle` (37 INFO, 17 SCPT) | native `Actor.SetCombatStyle` (`command_rows_fallout4.py`) | ✔ |
| **Stimpak** | `HealCompanion` 0x756490 (`:3159–3216`): below a health threshold or with a crippled limb, uses one of the player's stimpaks, restores all limbs, plays a line | **none**; FO4's heal is for bleedout only: the gate 0xbb1440 needs KeywordPlayerCanStimpak and a stimpak (a repair kit for robots), a teammate, and life state 7 or 8 (0xbb14b8–0xbb14c7); no script heals outside it (`FollowersScript` command 9) | ✔ |
| Inventory | topic `FollowersTrade` → `OpenTeammateContainer` (14 INFO + 5 SCPT; FO3 19 INFO) | `OpenInventory(True)` (`constants_falloutnv.py:256`) | ✔ |
| Talk / Close | starts dialogue ◇ | FO4 activation talks | ◇ |

FNV has 8 companions (6 humanoid, ED-E, Rex); FO3 8 (Dogmeat, Jericho,
Fawkes, Charon, Clover, Butch, Star Paladin Cross, RL-3) ✔.

## Gear, perks, party size

| Rule | FNV / FO3 | Ours | Mark |
|---|---|---|---|
| Own weapons | the quest script returns each companion's `NV<Name>Weapons` and one `AmmoCompanion` round below 2 | converts | ✔ |
| Hire | `SetIgnoreFriendlyHits 1`, `AddPerk CompanionSuite` (25 INFO + 1 SCPT; an ability doing nothing) | `IgnoreFriendlyHits`; CompanionSuite written empty ([teammate perks](../fork/fo4_perks.md#teammate-perks)) | ✔ |
| Player perks | Spotting, Enhanced Sensors, Scribe Assistant, Whiskey Rose, Regular / Full Maintenance, Stealth Girl, Better Healing, Search and Mark; added on hire, removed on dismissal; FO3 none | plain `AddPerk` / `RemovePerk`; their entry points per [perk entry points](fallout_perk_entry_points.md) | ✔ / ◇ |
| Essential | engine, unless Hardcore; a destroyed ED-E is rebuilt outside Hardcore | `F3NV_Hardcore.GuardCompanions` sets followers essential while Hardcore is off (FNV only; FO3 companions stay mortal) | ✔ |
| Party size | 1 humanoid + 1 critter by `bHumanoidInParty` / `bCritterInParty` in hire conditions (98 / 18 sites) | script rule converts | ✔ |

## Summary for the run session

1. **Companions can't be made Aggressive**: FO4 hard-codes FNV's Passive
   rule for every teammate (0xc7b260), so FNV's default holds, but the
   wheel's Aggressive setting (`FollowerSwitchAggressive`, 53 sites) has no
   effect; Aggression is not read for teammates. An aggressive companion
   would need a script that starts combat on nearby hostiles.
2. **The stimpak button has no counterpart**: no healing or limb restore of
   a companion outside FO4's bleedout.
3. No wheel (plan G13): its buttons are dialogue topics; Near / Far only as
   dialogue choices.
4. Hiring, trading, the 7-day dismissal and companion perks are unplayed.
