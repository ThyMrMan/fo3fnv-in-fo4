ScriptName F3NV_CreatureLevelCombat extends ActiveMagicEffect Hidden
{FNV's level term of a creature's Combat Skill: a creature whose level follows the player's adds its level (at least 1) x fCreatureCalcCombat (2) to it, and FNV reads Combat Skill for every weapon skill. An ability on those creatures adds the term to each skill while it runs. See docs/fork/fo4_build_next.md#creature-skill}

ActorValue[] Property Skills Auto Const
{The weapon skills FNV reads Combat Skill for.}
Float Property PerLevel = 2.0 Auto Const
{FalloutNV.esm's fCreatureCalcCombat.}
Float Added

Event OnEffectStart(Actor akTarget, Actor akCaster)
  int level = akTarget.GetLevel()
  if level < 1
    level = 1
  endif
  Added = level * PerLevel
  AddToSkills(akTarget, Added)
EndEvent

Event OnEffectFinish(Actor akTarget, Actor akCaster)
  AddToSkills(akTarget, -Added)
  Added = 0.0
EndEvent

Function AddToSkills(Actor akTarget, float afAmount)
  {Add afAmount to each of Skills on akTarget.}
  int i = 0
  while i < Skills.Length
    akTarget.ModValue(Skills[i], afAmount)
    i += 1
  endwhile
EndFunction
