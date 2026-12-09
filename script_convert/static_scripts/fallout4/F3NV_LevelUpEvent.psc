ScriptName F3NV_LevelUpEvent extends Quest Hidden
{Started by the Story Manager as the player's level rises (event LEVL, IncreaseLevel); it stops first, so the next level finds it free, then hands the level-up to F3NV_CharacterRules, which opens the level-up menu as FO3/FNV do. See docs/reference/fallout_leveling.md#a-level-up}

F3NV_CharacterRules Property Rules Auto Const

Event OnStoryIncreaseLevel(int aiNewLevel)
  Stop()
  Rules.LevelGained()
EndEvent
