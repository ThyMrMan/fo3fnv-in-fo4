ScriptName F3NV_SpeechFailed extends TopicInfo Hidden
{A Speech challenge's failing answer, on its line, as it begins: counts one of FNV's Speech Failures, and lowers the speaker's disposition toward the player as FO3 does for a challenge of Difficulty (F3NV_FalloutStandings.SpeechChallengeLost). See docs/fork/fo4_pipeline.md#challenges-totals}

F3NV_Challenges Property Challenges Auto Const
F3NV_FalloutStandings Property Standings Auto Const
Float Property Difficulty Auto Const
{The challenge's difficulty (iSpeechChallengeDifficulty of its DNAM level).}

Event OnBegin(ObjectReference akSpeakerRef, Bool abHasBeenSaid)
  If Challenges
    Challenges.CountGame("Speech Failures")
  EndIf
  If Standings
    Standings.SpeechChallengeLost(akSpeakerRef as Actor, Difficulty)
  EndIf
EndEvent
