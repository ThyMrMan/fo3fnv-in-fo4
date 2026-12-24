; Fallout 4 overrides for TES4_TwoStateActivator.psc: a player teammate's default activation by the player opens
; FNV's companion wheel (F3NV_CompanionWheel), as FNV's own default activation of a teammate does.
; See docs/fork/fo4_pipeline.md#companion-wheel

; fallout4: replaces DefaultActivate 3eb48c5f85ac78f19e35d4fbfefda62575c4b501
Function DefaultActivate(ObjectReference akTarget, ObjectReference akActionRef) Global
  If akActionRef == None
    Return
  EndIf
  TES4_Terminal term = akTarget as TES4_Terminal
  TES4_TwoStateActivator twoState = akTarget as TES4_TwoStateActivator
  If term
    term.TES4Open(akActionRef)
  ElseIf twoState
    twoState.TES4SetOpen(twoState.TES4OpenState() != 1)
  ElseIf !F3NV_CompanionWheel.Opened(akTarget, akActionRef)
    akTarget.Activate(akActionRef, true)
  EndIf
EndFunction
