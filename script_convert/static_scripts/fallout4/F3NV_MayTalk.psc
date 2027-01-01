ScriptName F3NV_MayTalk extends Actor Hidden
{An actor the player may talk to in FO3/FNV, on a Fallout 4 race that allows no talk (EyeBotRace, MoleratRace): without this, activating it finds no greeting at all. FO3 and FNV keep the permission on each creature, Fallout 4 on the race, with this native overriding it per actor as vanilla does for its talking dogs.}

Event OnInit()
  AllowPCDialogue(True)
EndEvent

Event OnLoad()
  AllowPCDialogue(True)
EndEvent
