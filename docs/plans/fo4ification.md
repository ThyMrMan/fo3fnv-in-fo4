# FO4ification: Fallout 4's own systems in the converted games

Status: PLAN

A later, optional layer over the faithful conversion: the converted Fallout 3
and New Vegas played with Fallout 4's systems where the player wants them. It
comes after [1.0](fo4_release_1_0.md#after). The faithful conversion stays
the default and keeps every rule it has; nothing here changes what a player
gets who does not choose it.

## <a id="scope"></a>What it holds

| Piece | Issue | In it |
|---|---|---|
| Fallout 4 style combat | [#117](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/117) | Yes |
| Fallout 4's Survival in place of Hardcore | [#122](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/122) | Yes |
| Weapon and armor customization | [#118](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/118) | Candidate |
| Settlement building | [#119](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/119) | Candidate |
| Power armor as frame and pieces | [#120](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/120) | Candidate |
| Companion affinity | [#121](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/121) | Candidate |

**The companion wheel is not FO4ification.** It is New Vegas's own, so it
belongs to the faithful conversion
([#213](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/213),
[the wheel](../fork/fo4_plan_closing_drift.md#g13)). #121 is affinity only.

## <a id="delivery"></a>How a player gets it

Either an optional mod over the converted plugins, or an option the app sets
when it converts. Which one a piece can use depends on where its faithful
rule lives today:

| Where the rule lives | Example | Can an optional mod undo it? |
|---|---|---|
| A switch the DLL or a quest reads in game | Flat Damage Threshold: `F3NV_Damage.SetRules`, off until called ([spin-offs](../fork/spin_offs.md#today)); Hardcore: the `F3NV_Hardcore` global ([switch](../fork/fo4_hardcore.md#switch)) | Yes: leave it off |
| A value written into the converted records | Gore, limb damage, AP and XP settings ([carried settings](../fork/fo4_combat_feel.md#carried-settings)); each gun's aim cone | Only by overriding every such record, so a conversion option is simpler |

So combat (#117) is mostly a conversion option, or needs its record values
behind a switch first. Survival (#122) is mostly data; see below.

## <a id="survival"></a>Survival today

Fallout 4's Survival already runs in a converted game: `HC_Manager` runs at
difficulty 6 and our Hardcore is its own switch
([approach](../fork/fo4_hardcore.md#switch)). What a converted item does
under it, read from `HC_ManagerScript.psc` against
`fo4_import/spike/consumables.py`:

- **Food** feeds the player: converted food carries `ObjectTypeFood`, the
  keyword `HC_Manager` checks.
- **Drink** never quenches thirst: `HC_Manager` checks its
  `QuenchesThirstKeywords` list, and converted drinks carry only
  `ObjectTypeDrink`. Not checked in game.
- Beds, disease risk and caffeine keywords are not looked at yet.

## <a id="questions"></a>Design questions to answer first

1. One FO4ification switch, or each piece on its own?
2. For each piece: an optional mod or a conversion option (table
   [above](#delivery))?
3. Survival and Hardcore together, or Survival replacing Hardcore?
4. Which candidates belong in it?
