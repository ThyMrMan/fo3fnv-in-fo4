ScriptName F3NV_SpeechFailed extends TopicInfo Hidden
{A Speech check's failing answer, on its line: counts one of FNV's Speech Failures as it begins. See docs/fork/fo4_pipeline.md#challenges-totals}

F3NV_Challenges Property Challenges Auto Const

Event OnBegin(ObjectReference akSpeakerRef, Bool abHasBeenSaid)
  If Challenges
    Challenges.CountGame("Speech Failures")
  EndIf
EndEvent
