ScriptName F3NV_Hardcore extends Quest
{FNV's Hardcore mode on Fallout 4, in place of Survival's needs, on a start-game quest of the game plugin. Needs (Dehydration, Hunger, Sleep Deprivation, FNV's 0 to 1000) rise at FNV's rates per game hour while it is on, sleep lowers Sleep Deprivation and does not mend Health or limbs, a stage change shows FNV's message and its effects (Stages, conditioned on the need's range), the last stage kills. F3NV.dll (F3NV_HardcoreNative.Track) weighs ammo and shows the needs on the HUD while the Hardcore global is on. Converted scripts call SetHardcore, IsOn, IsAlways and Reward; need effects call Need. Outside Hardcore mode the player's teammates are essential, as FNV's engine has them. A character who picks Survival after FNV's choice gets Hardcore instead of Survival's needs. See docs/fork/fo4_hardcore.md#built}

GlobalVariable Property Hardcore Auto Const Mandatory
{1 while Hardcore mode is on; record conditions read it for FNV's IsHardcore.}
GlobalVariable Property Always Auto Const Mandatory
{1 while Hardcore mode has been on since the start (FNV's IsAlwaysHardcore, the ending's reward).}
ActorValue[] Property Needs Auto Const
{Dehydration, Hunger, Sleep Deprivation.}
Float[] Property PerHour Auto Const
{Points each need gains per game hour (FNV's rate settings and TimeScale).}
Float[] Property Thresholds Auto Const
{Each need's five stage thresholds, need * 5 + stage (FNV's DEHY, HUNG and SLPD records); the fifth kills.}
Potion[] Property Stages Auto Const
{Each need's first four stages, need * 4 + stage - 1: FNV's stage effects, each conditioned on the need's range.}
Float Property SleepRestore = 60.0 Auto Const
{Sleep Deprivation lost per hour slept (fHCSleepRestorationMod).}
Message[] Property Raised Auto Const
Message[] Property Lowered Auto Const
Message Property MenuOn Auto Const
{The Hardcore item's box while on: the three needs, then Keep it on / Turn it off.}
Message Property MenuOff Auto Const
{The Hardcore item's box while off: Turn it on / Keep it off.}
Message Property SurvivalOff Auto Const
Potion Property Hotkey Auto Const
{The Hardcore item, given with FNV's choice.}
ActorValue[] Property Limbs Auto Const
ActorValue Property Health Auto Const
{Sleep in Hardcore mends neither Health nor the limbs: FNV heals in full at the end of sleep only outside Hardcore.}
Hardcore:HC_ManagerScript Property HC_Manager Auto Const
GlobalVariable[] Property SurvivalRules Auto Const
{Survival's sustenance, sleep, disease and adrenaline rules, turned off for a character on Hardcore.}

Message Property Rewarded Auto Const
{The ending's notice for a character always in Hardcore mode (FNV's achievement).}
Bool Property Switch Auto
{The Mod Configuration Menu's switch: the mode it wants, set as the pause menu closes.}

Int Property TickTimer = 1 AutoReadOnly
Int Property CompanionTimer = 2 AutoReadOnly
Float Property CompanionSeconds = 3.0 AutoReadOnly
Float Property TickHours = 0.1 AutoReadOnly
Int Property SleepNeed = 2 AutoReadOnly
Int Property SurvivalDifficulty = 6 AutoReadOnly

Bool Offered
Bool EverOff
Bool Sleeping
Bool Paused
Float LastTime
Int[] Stage
Float[] LiveThresholds
Float[] LimbCache
Float HealthCache
Actor[] Guarded

Event OnQuestInit()
  F3NV_HardcoreNative.Track(Hardcore, Needs)
  Stage = new Int[3]
  LimbCache = new Float[6]
  Actor player = Game.GetPlayer()
  RegisterForRemoteEvent(player, "OnPlayerLoadGame")
  RegisterForRemoteEvent(player, "OnDifficultyChanged")
  RegisterForPlayerSleep()
  Listen()
EndEvent

Event Actor.OnPlayerLoadGame(Actor akSender)
  F3NV_HardcoreNative.Track(Hardcore, Needs)
  RegisterForPlayerSleep()
  If Offered && Game.GetDifficulty() == SurvivalDifficulty
    TurnSurvivalOff()
  EndIf
  Listen()
EndEvent

Function Listen()
  {Keep the settings switch on the mode, hear the pause menu and watch the companions (again on each load).}
  Switch = IsOn()
  RegisterForMenuOpenCloseEvent("PauseMenu")
  StartTimer(CompanionSeconds, CompanionTimer)
EndFunction

Event OnMenuOpenCloseEvent(String asMenuName, Bool abOpening)
  If !abOpening && Switch != IsOn()
    SetHardcore(Switch)
  EndIf
EndEvent

Event OnTimer(Int aiTimerID)
  GuardCompanions()
  StartTimer(CompanionSeconds, CompanionTimer)
EndEvent

Function GuardCompanions()
  {Outside Hardcore mode make each teammate essential; give back the actor's own state in it, or as one leaves.}
  If !Guarded
    Guarded = new Actor[0]
  EndIf
  Bool mortal = IsOn()
  Actor[] followers = Game.GetPlayerFollowers()
  Int i = 0
  While followers && i < followers.Length
    If !mortal && followers[i].IsPlayerTeammate() && !followers[i].IsEssential()
      followers[i].SetEssential(True)
      If Guarded.Find(followers[i]) < 0
        Guarded.Add(followers[i])
      EndIf
    EndIf
    i += 1
  EndWhile
  i = Guarded.Length - 1
  While i >= 0
    If !Guarded[i]
      Guarded.Remove(i)
    ElseIf mortal || !Guarded[i].IsPlayerTeammate()
      Guarded[i].SetEssential(False)
      Guarded.Remove(i)
    EndIf
    i -= 1
  EndWhile
EndFunction

Function Reward(F3NV_Hardcore akMode) Global
  {FNV's ending, AddAchievement 30: the notice that the game was finished in Hardcore mode (FO4 has no such achievement).}
  If akMode && akMode.IsAlways() && akMode.Rewarded
    akMode.Rewarded.Show()
  EndIf
EndFunction

Event Actor.OnDifficultyChanged(Actor akSender, Int aOldDifficulty, Int aNewDifficulty)
  If Offered && aNewDifficulty == SurvivalDifficulty
    Utility.Wait(1.0)
    TurnSurvivalOff()
    SurvivalOff.Show()
    SetHardcore(True)
  EndIf
EndEvent

Bool Function IsOn()
  Return Hardcore.GetValue() != 0.0
EndFunction

Bool Function IsAlways()
  Return Always.GetValue() != 0.0
EndFunction

Function SetHardcore(Bool on)
  {FNV's SetHardcore: the intro's choice, the Hardcore item, or Survival picked. Turning it off resets the needs and loses the ending's reward for good; the first call gives the Hardcore item.}
  Actor player = Game.GetPlayer()
  If !Offered
    Offered = True
    If player.GetItemCount(Hotkey) == 0
      player.AddItem(Hotkey, 1, True)
    EndIf
  EndIf
  Switch = on
  If !on
    EverOff = True
    Always.SetValue(0.0)
  EndIf
  If on == IsOn()
    Return
  EndIf
  If on
    Hardcore.SetValue(1.0)
    If !EverOff
      Always.SetValue(1.0)
    EndIf
    StartNeeds()
  Else
    Hardcore.SetValue(0.0)
    StopNeeds()
  EndIf
  GuardCompanions()
EndFunction

Function Need(Int need, Float amount)
  {An FNV need effect: change need `need` by `amount` while Hardcore mode is on.}
  If IsOn()
    ModNeed(need, amount)
  EndIf
EndFunction

Function Menu()
  {The Hardcore item: the needs and a switch.}
  Actor player = Game.GetPlayer()
  If IsOn()
    Advance()
    If MenuOn.Show(player.GetValue(Needs[0]), player.GetValue(Needs[1]), player.GetValue(Needs[2])) == 1
      SetHardcore(False)
    EndIf
  ElseIf MenuOff.Show() == 0
    SetHardcore(True)
  EndIf
EndFunction

Function StartNeeds()
  Actor player = Game.GetPlayer()
  LastTime = Utility.GetCurrentGameTime()
  Int i = 0
  While i < Needs.Length
    Stage[i] = StageOf(i, player.GetValue(Needs[i]))
    ApplyStage(i)
    i += 1
  EndWhile
  StartTimerGameTime(TickHours, TickTimer)
EndFunction

Function StopNeeds()
  {Needs back to 0 (the stage effects stop by their conditions).}
  Actor player = Game.GetPlayer()
  CancelTimerGameTime(TickTimer)
  Int i = 0
  While i < Needs.Length
    player.SetValue(Needs[i], 0.0)
    Stage[i] = 0
    i += 1
  EndWhile
EndFunction

Event OnTimerGameTime(Int aiTimerID)
  If IsOn()
    Advance()
    StartTimerGameTime(TickHours, TickTimer)
  EndIf
EndEvent

Function ToggleTracking(Bool abOn)
  {JIP ToggleHardcoreTracking: pause (False) or resume (True) hardcore need accumulation.}
  Paused = !abOn
  If abOn
    LastTime = Utility.GetCurrentGameTime()
  EndIf
EndFunction

Function Advance()
  {Each need's gain since the last call; Sleep Deprivation holds while sleeping.}
  Float now = Utility.GetCurrentGameTime()
  Float hours = (now - LastTime) * 24.0
  LastTime = now
  If hours <= 0.0 || Paused
    Return
  EndIf
  Int i = 0
  While i < Needs.Length
    If i != SleepNeed || !Sleeping
      ModNeed(i, PerHour[i] * hours)
    EndIf
    i += 1
  EndWhile
EndFunction

Float Function ThresholdAt(Int aiIndex)
  {Runtime threshold at aiIndex (LiveThresholds when overridden via SetStageThreshold, else Thresholds).}
  If LiveThresholds && aiIndex < LiveThresholds.Length
    Return LiveThresholds[aiIndex]
  EndIf
  Return Thresholds[aiIndex]
EndFunction

Function SetStageThreshold(String asStage, Float afThreshold)
  {JIP SetHardcoreStageThreshold: overrides a Dehydration/Hunger/Sleep stage threshold at runtime.}
  If !LiveThresholds
    LiveThresholds = new Float[Thresholds.Length]
    Int i = 0
    While i < Thresholds.Length
      LiveThresholds[i] = Thresholds[i]
      i += 1
    EndWhile
  EndIf
  Int idx = -1
  If asStage == "Water1"
    idx = 0
  ElseIf asStage == "Water2"
    idx = 1
  ElseIf asStage == "Water3"
    idx = 2
  ElseIf asStage == "Water4"
    idx = 3
  ElseIf asStage == "Water5"
    idx = 4
  ElseIf asStage == "Hunger1"
    idx = 5
  ElseIf asStage == "Hunger2"
    idx = 6
  ElseIf asStage == "Hunger3"
    idx = 7
  ElseIf asStage == "Hunger4"
    idx = 8
  ElseIf asStage == "Hunger5"
    idx = 9
  ElseIf asStage == "Sleep1"
    idx = 10
  ElseIf asStage == "Sleep2"
    idx = 11
  ElseIf asStage == "Sleep3"
    idx = 12
  ElseIf asStage == "Sleep4"
    idx = 13
  ElseIf asStage == "Sleep5"
    idx = 14
  EndIf
  If idx >= 0 && idx < LiveThresholds.Length
    LiveThresholds[idx] = afThreshold
  EndIf
EndFunction

Function ModNeed(Int need, Float amount)
  {Change need `need` by `amount`, kept from 0 to its last threshold; a new stage shows FNV's message and its effects.}
  Actor player = Game.GetPlayer()
  Float value = player.GetValue(Needs[need]) + amount
  Float top = ThresholdAt(need * 5 + 4)
  If value < 0.0
    value = 0.0
  ElseIf value > top
    value = top
  EndIf
  player.SetValue(Needs[need], value)
  Int now = StageOf(need, value)
  If now == Stage[need]
    Return
  ElseIf now > Stage[need]
    Raised[need].Show()
  Else
    Lowered[need].Show()
  EndIf
  Stage[need] = now
  ApplyStage(need)
EndFunction

Int Function StageOf(Int need, Float value)
  Int reached = 0
  While reached < 5 && value >= ThresholdAt(need * 5 + reached)
    reached += 1
  EndWhile
  Return reached
EndFunction

Function ApplyStage(Int need)
  {The stage's effects (its potion, conditioned on the need's range, as Survival's stages); the last stage kills.}
  Int reached = Stage[need]
  If reached >= 5
    Game.GetPlayer().Kill()
  ElseIf reached > 0
    Game.GetPlayer().EquipItem(Stages[need * 4 + reached - 1], False, True)
  EndIf
EndFunction

Event OnPlayerSleepStart(Float afSleepStartTime, Float afDesiredSleepEndTime, ObjectReference akBed)
  If !IsOn()
    Return
  EndIf
  Advance()
  Sleeping = True
  Actor player = Game.GetPlayer()
  HealthCache = player.GetValue(Health)
  Int i = 0
  While i < Limbs.Length
    LimbCache[i] = player.GetValue(Limbs[i])
    i += 1
  EndWhile
EndEvent

Event OnPlayerSleepStop(Bool abInterrupted, ObjectReference akBed)
  {The hours slept raise thirst and hunger, lower Sleep Deprivation by SleepRestore each; Health and limbs stay as they were.}
  If !Sleeping
    Return
  EndIf
  Float slept = (Utility.GetCurrentGameTime() - LastTime) * 24.0
  Advance()
  Sleeping = False
  ModNeed(SleepNeed, -SleepRestore * slept)
  Actor player = Game.GetPlayer()
  Float mended = player.GetValue(Health) - HealthCache
  If Health && mended > 0.0
    player.DamageValue(Health, mended)
  EndIf
  Int i = 0
  While i < Limbs.Length
    Float healed = player.GetValue(Limbs[i]) - LimbCache[i]
    If healed > 0.0
      player.DamageValue(Limbs[i], healed)
    EndIf
    i += 1
  EndWhile
EndEvent

Function TurnSurvivalOff()
  {Survival's own shutdown, then its need, disease and adrenaline rules off; its other rules stay.}
  HC_Manager.ShutdownHardcore()
  Int i = 0
  While i < SurvivalRules.Length
    SurvivalRules[i].SetValue(0.0)
    i += 1
  EndWhile
  KeepSurvivalRules()
EndFunction

Function KeepSurvivalRules()
  {Give back what the shutdown ended besides the needs: slow respawn, overweight damage, Fallout 4's companions waiting for a stimpak.}
  HC_Manager.HC_HoursToRespawnCellMult.SetValue(HC_Manager.HoursToRespawnCellMult)
  HC_Manager.HC_HoursToRespawnCellClearedMult.SetValue(HC_Manager.HoursToRespawnCellClearedMult)
  HC_Manager.HandleEncumbranceTimer()
  Actor companion = HC_Manager.Companion.GetActorReference()
  If companion
    HC_Manager.CompanionSetNoBleedoutRecovery(companion, True)
  EndIf
  companion = HC_Manager.DogmeatCompanion.GetActorReference()
  If companion
    HC_Manager.CompanionSetNoBleedoutRecovery(companion, True)
  EndIf
EndFunction
