ScriptName F3NV_RadioLine extends TopicInfo Hidden
{An FO3/FNV radio line on Fallout 4: as it begins, it tells its station (its quest's F3NV_RadioPlaylist) that it was said, its song and the step its Choices make. The quest is asked for then: a property naming it binds None while the quest has not started, each time the line loads.
See: docs/commentary/script_convert.md#radio-line-station}

Int Property Song Auto Const
{This line's song number in the station (0 for a spoken line).}
Int Property NextStep Auto Const
{The step that follows this line (1-based; 1 is RadioHello).}

Event OnBegin(ObjectReference akSpeakerRef, bool abHasBeenSaid)
  (GetOwningQuest() as F3NV_RadioPlaylist).LineBegan(Song, NextStep)
EndEvent
