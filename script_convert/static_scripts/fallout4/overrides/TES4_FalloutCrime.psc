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
