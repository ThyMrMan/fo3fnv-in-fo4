ScriptName F3NV_RecipeMenuPlayer extends ReferenceAlias Hidden
{The player's alias on the recipe menu quest: registers the menu again on each load (F4SE forgets it). See docs/fork/fo4_crafting_plan.md#built}

Event OnPlayerLoadGame()
  (GetOwningQuest() as F3NV_RecipeMenu).Loaded()
EndEvent
