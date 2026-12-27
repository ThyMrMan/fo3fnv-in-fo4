ScriptName F3NV_VoidChance extends Actor Hidden
{A placed actor whose FNV leveled base could draw a void creature (FNV's chance of nothing), which kills and destroys itself: it rolls that chance when its script starts, and a reset starts the script again. Dead and deleted is how the engine leaves an old corpse: quests see it dead, an enable parent cannot bring it back, and a respawn does. A disabled actor would never respawn, and one with an enable parent cannot be disabled. The void stays out of the lists, since Fallout 4 draws each template part from a list on its own.}

Float Property Chance Auto Const
{The share of the base's draws that were void in FNV.}

Event OnInit()
  If Utility.RandomFloat() < Chance
    KillSilent()
    Delete()
  EndIf
EndEvent
