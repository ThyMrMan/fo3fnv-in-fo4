ScriptName F3NV_CompanionWheelPlayer extends ReferenceAlias Hidden
{The player's alias on the companion wheel's quest: registers the menu again on each load (F4SE forgets it) and checks the teammates. See docs/fork/fo4_pipeline.md#companion-wheel}

Event OnPlayerLoadGame()
  (GetOwningQuest() as F3NV_CompanionWheel).Loaded()
EndEvent
