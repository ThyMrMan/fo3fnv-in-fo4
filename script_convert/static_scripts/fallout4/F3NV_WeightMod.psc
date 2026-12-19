ScriptName F3NV_WeightMod extends ActiveMagicEffect
{Registers an FNV item-weight perk rule (Pack Rat, Heavyweight) with F3NV.dll while active and on save load. See docs/fork/fo4_perks.md#activate}

Float Property MinWeight = 0.0 Auto Const
Float Property MaxWeight = 0.0 Auto Const
Float Property Mult = 0.5 Auto Const
Bool Property WeaponsOnly = False Auto Const

Event OnEffectStart(Actor akTarget, Actor akCaster)
  If akTarget == Game.GetPlayer()
    RegisterForRemoteEvent(akTarget, "OnPlayerLoadGame")
    Apply()
  EndIf
EndEvent

Event Actor.OnPlayerLoadGame(Actor akSender)
  Apply()
EndEvent

Event OnEffectFinish(Actor akTarget, Actor akCaster)
  If akTarget == Game.GetPlayer()
    UnregisterForRemoteEvent(akTarget, "OnPlayerLoadGame")
    F3NV_Combat.ClearWeightRule(GetBaseObject())
  EndIf
EndEvent

Function Apply()
  {Install this perk's weight multiplier in F3NV.dll.}
  F3NV_Combat.SetWeightRule(GetBaseObject(), MinWeight, MaxWeight, Mult, WeaponsOnly)
EndFunction
