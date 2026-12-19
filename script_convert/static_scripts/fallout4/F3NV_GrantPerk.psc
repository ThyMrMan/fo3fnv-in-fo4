ScriptName F3NV_GrantPerk extends ActiveMagicEffect Const
{Grants a vanilla Fallout 4 perk while this converted perk's ability is active (e.g. FO3/FNV Mysterious Stranger granting Fallout4.esm's MysteriousStranger01). See docs/fork/fo4_perks.md#activate}

Perk Property Granted Auto Const

Event OnEffectStart(Actor akTarget, Actor akCaster)
  If akTarget && Granted && !akTarget.HasPerk(Granted)
    akTarget.AddPerk(Granted)
  EndIf
EndEvent

Event OnEffectFinish(Actor akTarget, Actor akCaster)
  If akTarget && Granted && akTarget.HasPerk(Granted)
    akTarget.RemovePerk(Granted)
  EndIf
EndEvent
