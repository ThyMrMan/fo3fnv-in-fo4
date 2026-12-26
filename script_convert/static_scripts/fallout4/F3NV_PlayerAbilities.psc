ScriptName F3NV_PlayerAbilities extends Quest Hidden
{Abilities another start-game quest's player alias gives. Fallout 4 gives an alias's spells only as the alias fills, so a game saved before one was added never gets it; this start-game quest gives the missing ones as it starts and on every load. See docs/fork/fo4_pipeline.md#alias-abilities}

Spell[] Property Abilities Auto Const
Float Property AliasTime = 5.0 Auto Const
{Seconds a new game's alias has to give them first.}

Event OnQuestInit()
  RegisterForRemoteEvent(Game.GetPlayer(), "OnPlayerLoadGame")
  Utility.Wait(AliasTime)
  GiveMissing(Game.GetPlayer())
EndEvent

Event Actor.OnPlayerLoadGame(Actor akSender)
  GiveMissing(akSender)
EndEvent

Function GiveMissing(Actor akPlayer)
  {Give akPlayer every ability it lacks.}
  Int i = 0
  While i < Abilities.Length
    If Abilities[i] && !akPlayer.HasSpell(Abilities[i])
      akPlayer.AddSpell(Abilities[i], False)
    EndIf
    i += 1
  EndWhile
EndFunction
