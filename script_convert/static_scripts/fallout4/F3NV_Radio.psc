ScriptName F3NV_Radio Hidden
{FO3/FNV radio lines on Fallout 4. FNV plays a station's lines, and runs their scripts, only while the player listens; FO4's station scenes run all the time. A radio line's speaker is its station's transmitter, whose base carries F3NV_RadioStation naming its frequency and program.}

bool Function Heard(ObjectReference akSpeaker) Global
  {Whether the player hears akSpeaker's station (F3NV_RadioPlaylist.Heard; before its program starts, the Pip-Boy listening on its frequency); true for any other speaker.}
  F3NV_RadioStation station = akSpeaker as F3NV_RadioStation
  If !station
    Return True
  ElseIf station.Playlist
    Return station.Playlist.Heard()
  EndIf
  Return Game.IsPlayerListening(station.Frequency)
EndFunction
