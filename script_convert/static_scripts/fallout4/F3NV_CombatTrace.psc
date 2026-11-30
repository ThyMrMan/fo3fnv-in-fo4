ScriptName F3NV_CombatTrace extends Quest
{The session trace's fight watch, on a start-game helper quest: every Interval seconds, while the trace is on and the player is in combat, TES4Polyfill.TraceCombat writes where each actor near the player stands. See docs/fork/fo4_pipeline.md#trace}

Float Property Interval = 2.0 Auto Const
{Seconds between checks.}

Event OnQuestInit()
  StartTimer(Interval)
EndEvent

Event OnTimer(Int aiTimerID)
  TES4Polyfill.TraceCombat()
  StartTimer(Interval)
EndEvent
