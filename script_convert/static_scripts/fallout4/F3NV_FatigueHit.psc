ScriptName F3NV_FatigueHit extends ActiveMagicEffect Const
{Contact hit effect damaging an actor's FO3/FNV Fatigue by Amount (e.g. 12 Gauge Bean Bag rounds).}

ActorValue Property Fatigue Auto Const
Float Property Amount Auto Const

Event OnEffectStart(Actor akTarget, Actor akCaster)
  TES4Polyfill.ChangeFatigue(akTarget, Fatigue, 2, Amount)
EndEvent
