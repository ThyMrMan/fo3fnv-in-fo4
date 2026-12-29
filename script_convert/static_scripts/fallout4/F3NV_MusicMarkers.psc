ScriptName F3NV_MusicMarkers extends Quest
{The FO3/FNV audio markers of one plugin that scripts turn on and off, on a start-game quest of that plugin: plays the music of the nearest enabled marker whose circle the player stands in. Marker m is Markers[m] at (X[m], Y[m]) in worldspace Worlds[m]; its circles are First[m] to First[m + 1] - 1, widest first, each a radius (Reach) and the music inside it (Music). Tested every Interval seconds. See docs/fork/fo4_pipeline.md#music-switches}

ObjectReference[] Property Markers Auto Const
WorldSpace[] Property Worlds Auto Const
Float[] Property X Auto Const
Float[] Property Y Auto Const
Int[] Property First Auto Const
Float[] Property Reach Auto Const
MusicType[] Property Music Auto Const
Float Property Interval = 2.0 Auto Const
{Seconds between tests.}

MusicType Playing

Event OnQuestInit()
  StartTimer(0.1)
EndEvent

Event OnTimer(Int aiTimerID)
  Check()
  StartTimer(Interval)
EndEvent

Function Check()
  {Play the music of where the player stands now, in place of the last.}
  MusicType now = MusicHere()
  If now == Playing
    Return
  EndIf
  MusicType before = Playing
  Playing = now
  If now
    now.Add()
  EndIf
  If before
    before.Remove()
  EndIf
EndFunction

MusicType Function MusicHere()
  {The music of the nearest enabled marker the player is within: that of its smallest circle around the player. None for none.}
  Actor player = Game.GetPlayer()
  WorldSpace world = player.GetWorldSpace()
  If !world
    Return None
  EndIf
  Float px = player.GetPositionX()
  Float py = player.GetPositionY()
  Int nearest = -1
  Float least = 0.0
  Int m = 0
  While m < Markers.Length
    If Worlds[m] == world
      Float away = Math.sqrt((px - X[m]) * (px - X[m]) + (py - Y[m]) * (py - Y[m]))
      If away <= Reach[First[m]] && (nearest < 0 || away < least) && Markers[m] && !Markers[m].IsDisabled()
        nearest = m
        least = away
      EndIf
    EndIf
    m += 1
  EndWhile
  If nearest < 0
    Return None
  EndIf
  Int c = First[nearest + 1] - 1
  While c > First[nearest] && least > Reach[c]
    c -= 1
  EndWhile
  Return Music[c]
EndFunction
