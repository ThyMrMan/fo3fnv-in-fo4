ScriptName F3NV_Meltdown extends ActiveMagicEffect
{FNV's Meltdown perk (entry 46): triggers a plasma explosion when an energy-weapon hit kills the target. See docs/fork/fo4_perks.md#activate}

Explosion Property Blast Auto Const

Bool fired

Event OnEffectStart(Actor akTarget, Actor akCaster)
  If akTarget && akTarget.IsDead()
    Explode(akTarget)
  EndIf
EndEvent

Event OnDying(Actor akKiller)
  Explode(GetTargetActor())
EndEvent

Function Explode(Actor akTarget)
  {Spawn Blast once at akTarget's position.}
  If !fired && akTarget && Blast
    fired = True
    akTarget.PlaceAtMe(Blast)
  EndIf
EndFunction
