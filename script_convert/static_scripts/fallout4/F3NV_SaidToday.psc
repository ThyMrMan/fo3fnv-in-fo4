ScriptName F3NV_SaidToday extends TopicInfo Hidden
{FO3/FNV Say Once a Day on Fallout 4: as one copy of the line begins, its speaker keeps the game day it may say the line again, half a day on (fSayOncePerDayInfoTimer, 12 hours), which every copy's condition reads. Fallout 4's own Reset Hours is one clock for every speaker. See docs/fork/fo4_pipeline.md#say-once-a-day}

ActorValue Property Until Auto Const
{This line's value: the game day its speaker may say it again.}
ActorValue Property AlsoUntil Auto Const
{The Speech challenge's this failing answer rests too; None for any other line.}
GlobalVariable Property GameDaysPassed Auto Const

Event OnBegin(ObjectReference akSpeakerRef, bool abHasBeenSaid)
  If akSpeakerRef
    Float day = GameDaysPassed.GetValue() + 0.5
    akSpeakerRef.SetValue(Until, day)
    If AlsoUntil
      akSpeakerRef.SetValue(AlsoUntil, day)
    EndIf
  EndIf
EndEvent
