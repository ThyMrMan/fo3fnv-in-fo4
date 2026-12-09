ScriptName F3NV_HardcoreNeed extends ActiveMagicEffect Hidden
{An FNV Hardcore need effect on a consumable: changes need Need (0 Dehydration, 1 Hunger, 2 Sleep Deprivation) by Amount, FNV's own points (raising it when positive), while Hardcore mode is on; a food's Amount scales with the player's Survival as FNV scales food. See docs/fork/fo4_hardcore.md#survival}

F3NV_Hardcore Property Manager Auto Const Mandatory
Int Property Need Auto Const
Float Property Amount Auto Const
{FNV's magnitude, as vanilla's AddictionOddsScript carries its Magnitude: FO4 effects cannot read their own.}
ActorValue Property Skill Auto Const
{Survival on a food's effect (Amount x (SkillBase + Survival x SkillMult)); none on another item's.}
Float Property SkillBase = 1.0 Auto Const
{fMagicSurvivalSkillBase.}
Float Property SkillMult Auto Const
{fMagicSurvivalSkillMult / 100.}

Event OnEffectStart(Actor akTarget, Actor akCaster)
  If akTarget == Game.GetPlayer()
    Float scale = 1.0
    If Skill
      scale = SkillBase + akTarget.GetValue(Skill) * SkillMult
    EndIf
    Manager.Need(Need, Amount * scale)
  EndIf
EndEvent
