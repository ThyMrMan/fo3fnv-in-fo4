# Crafting and repair: Fallout 3 / New Vegas against ours

What FNV's recipe menu and FO3's workbench do, how repair is capped, and what
our build does. Most of it is already in
[fo4_crafting_plan.md](../fork/fo4_crafting_plan.md#built) (census, stations,
routes) and [fo4_condition.md](../fork/fo4_condition.md#fnv-rules) (repair,
Jury Rigging, vendors); this page adds what those leave out.

**Marks.** ✔ read in code or data. ◇ inferred. ▫ wiki only.
`FalloutNV.exe` 1.4.0.525 (`references/fnv_decomp/src/`), `Fallout4.exe`
1.11.240. Settings are written **plugin value (exe default)**.

## FNV recipes

| Rule | Source | Mark |
|---|---|---|
| The station is the activator script's `ShowRecipeMenu <RCCT>`, not a keyword; skill from RCPE DATA; 14 multi-output (breakdown) recipes; none test Hardcore | crafting plan #census | ✔ |
| `CraftRecipe` removes ingredients × count (unequips a consumed weapon, clears consumed current ammo), **adds misc stat Items Crafted** by count, adds outputs; weapons and armor come at a set health ◇ full | 0x7284f0, `tescontainer.cpp:1887` | ✔ |
| **No XP for crafting** | same | ✔ |

RCPE: FalloutNV.esm 105, Dead Money 77, Honest Hearts 32, Old World Blues 29,
Lonesome Road 30, Gun Runners' Arsenal 18 ✔.

## FO3 workbench: a script

Fallout3.esm has no RCPE ✔. `WorkBench` (ACTI 00075005, 47 placed) runs
`SchematicsWorkbenchScript` ✔: `GetHasNote` on 22 schematics; a 7-button
message; parts checked with `GetItemCount`, taken with `RemoveItem`; the
weapon added by `AddItemHealthPercent` at **Repair ÷ 100 × a per-weapon bonus
global** (0.75, raised to 1 and 1.25 as more copies of a schematic are read;
capped at 100); "Weapons Created" stat and an achievement. Anchorage and Zeta
have their own benches.

## Repair

| Rule | FNV | FO3 |
|---|---|---|
| Item repair cap (player) | 100 % ▫ (the exe computes a skill cap but does not apply it, per [fo4_condition.md](../fork/fo4_condition.md#fnv-rules)) | **fRepairSkillBase + (fRepairSkillMax − base) × Repair ÷ 100** ✔ (`Fallout3.exe 0x00584860`, `f3blk_00580000_o2.cpp:17660–17664`): 40 % + 0.6 % per point, applied via `Min(total, cap)` |
| Settings | both ESMs set only fItemRepairCostMult 2, fRepairSkillMax 10; exe: fRepairSkillBase 4, Max 9, fRepairMin 0.5, Max 2, fRepairScavengeMult 0.05 ✔ | same |
| `ComputeRepairAmount` | called from `repairmenu.cpp:302, 1032`, then clamped to 1.0; body not in the decomp ◇ | — |

FO4: no weapon or armor condition but power armor; workshop repair costs
fWorkshopRepairComponentMult 0.1 ◇ of the build components ✔ setting.

## Ours

| Rule | Ours | Gap |
|---|---|---|
| FNV recipes | `spike/crafting.py`: each plugin's RCPE → recipe tables (`F3NV_RecipeTable`) read by our own menu (`F3NV_RecipeMenu`); skill → a helper AV; conditions as dialogue's, then Papyrus rows; `ShowRecipeMenu` → `TES4RecipeMenu.Show(<category keyword>)` (crafting plan #built) | no item stats pane, icon, craft sound or Items Crafted stat: crafting plan |
| Items Crafted | none | not counted |
| **FO3 workbench** | stays an activator with its converted script ✔ (read in the built `.psc`): messages, item checks, `F3NV_ConditionCalls.AddWithHealth`; stat and achievement commented out | **not** in FO4's cooking menu, despite [fo4_plan_closing_drift.md](../fork/fo4_plan_closing_drift.md) |
| **Message numbers** | `ShowMessage` → `{p0}.Show({a1}, {a2})` (`script_convert/constants_falloutnv.py:103`): **arguments past the second are dropped**; FO4's `Message.Show` takes nine | e.g. `SchematicsWorkbenchFailureBottlecapMsg` (four `%.0f`) shows two; 7 FO3 and 6 FNV SCPT calls pass 3 or more |
| Player repair cap | FNV 100, FO3 the skill's ([repair cap](../fork/fo4_condition.md#repair-cap)) | none |

## Summary for the run session

1. **`ShowMessage` keeps only two numbers**: messages with three or more
   `%` slots (13 SCPT calls, e.g. FO3's workbench failure "you need X, Y, Z
   and N caps") show 0 for the rest. Lever: emit all arguments, up to nine,
   in `constants_falloutnv.py:103`.
2. **Doc fix**: `fo4_plan_closing_drift.md` says FO3's workbench plays in
   FO4's cooking menu; it stays FO3's scripted message menu.
3. FO3 caps player repair by Repair skill (40 % + 0.6 % a point ✔, `Fallout3.exe 0x00584860`); ours
   does too since 2026-12-31.
4. Items Crafted is counted for FNV's challenges. FO3's Weapons Created is not:
   Fallout 4's list of stats is fixed and has none
   ([misc stats](../commentary/script_convert.md#pc-misc-stat-names)).
