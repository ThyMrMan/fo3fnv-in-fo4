ScriptName F3NV_Talker extends ObjectReference
{An FO3/FNV talking activator (an intercom, a screen) whose own script has no OnActivate: FO3/FNV's own activation opens
its greeting, Fallout 4's says a hello at most, so that one is blocked and the player's opens the greeting here.
See: docs/fork/fo4_pipeline.md#talker-default}

Scene Property Greeting Auto Const
{The GREETING scene every NPC's talk opens with.}

Event OnLoad()
  BlockActivation(True)
EndEvent

Event OnActivate(ObjectReference akActionRef)
  If akActionRef == Game.GetPlayer()
    TES4Polyfill.OpenGreeting(Greeting, Self)
  EndIf
EndEvent
