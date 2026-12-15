ScriptName F3NV_SpeechCheck extends TopicInfo Hidden
{An FO3/FNV tagged answer line, as it begins: a check line (Skill) counts a Speech Failure when the player's value is below Required, else a Speech Success; a won Speech challenge (no Skill) gives its Xp and a Speech Success. See docs/reference/fallout_dialogue_checks.md#the-tag-both-games}

F3NV_Challenges Property Challenges Auto Const
ActorValue Property Skill Auto Const
Int Property Required Auto Const
Int Property Xp Auto Const

Event OnBegin(ObjectReference akSpeakerRef, Bool abHasBeenSaid)
  If Skill && (Game.GetPlayer().GetValue(Skill) as Int) < Required
    If Challenges
      Challenges.CountGame("Speech Failures")
    EndIf
    Return
  EndIf
  If Xp > 0
    TES4Polyfill.RewardXP(Xp)
  EndIf
  Game.IncrementStat("Speech Successes")
EndEvent
