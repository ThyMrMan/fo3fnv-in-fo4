; Fallout 4 blocks of TES4_FalloutCrime (script_convert/helpers_fallout4.py applies them).

; fallout4: replaces TES4Witnesses 7fdf68fa63bdbeb86c2e44f98246743c477824b7
Actor[] Function TES4Witnesses() Global
  {The loaded actors within 8192 units of the player (TES4Polyfill.ActorTypes) that detect the player (TES4Detects); Fallout 4 has no cell scan.}
  Actor[] found = new Actor[0]
  Actor player = Game.GetPlayer()
  Int[] types = TES4Polyfill.ActorTypes()
  Int t = 0
  While t < types.Length
    ObjectReference[] near = player.FindAllReferencesWithKeyword(Game.GetFormFromFile(types[t], "Fallout4.esm"), 8192.0)
    Int i = 0
    While i < near.Length
      Actor someone = near[i] as Actor
      If TES4Detects(someone) && found.Find(someone) < 0
        found.Add(someone)
      EndIf
      i += 1
    EndWhile
    t += 1
  EndWhile
  Return found
EndFunction

; fallout4: new
Function TES4StopAlarm(Actor akActor, FormList akEnemies) Global
  {[akActor.]StopCombatAlarmOnActor: every alarm aimed at akActor stops; for the player, every faction's player-enemy flag (akEnemies) clears too, as FalloutNV.exe 0x972840 does. See: docs/reference/fallout_crime_and_aggression.md#how-long}
  If !akActor
    Return
  EndIf
  akActor.StopCombatAlarm()
  If akActor == Game.GetPlayer() && akEnemies
    Int i = akEnemies.GetSize()
    While i > 0
      i -= 1
      TES4SetEnemy(akEnemies.GetAt(i) as Faction, False, akEnemies)
    EndWhile
  EndIf
EndFunction
