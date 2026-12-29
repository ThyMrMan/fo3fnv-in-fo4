ScriptName F3NV_State extends Quest
{Source-game state Fallout 4 does not keep, written by one script and read by others: which actors ignore crime (IgnoreCrime) with the crime faction each had, whether the source game's character generation is on (SetInCharGen), whether a script is still asking for lines (SayAsked, SaysPending), the speaker of the player's dialogue (Talker, the dialogue gate), the animations one script plays and another asks about (AnimPlayed), the corpses the player ate (Ate), and when a package SetPackDuration timed ends (TimePackage). The helper plugin's start-game quest; TES4Polyfill.IgnoreCrime, GetIgnoreCrime, SetInCharGen and GetInCharGen use it. The oldest of 128 ignoring actors, or recorded references, gives way. See docs/fork/fo4_plan_script_functions.md#ignore-crime}

Bool Property InCharGen Auto

Actor[] Ignoring
Faction[] CrimeFactions
Int Asking
Float LastAsked
ObjectReference[] AnimRefs
String[] AnimGroups
Float[] AnimStarts
Float[] AnimEnds
Int AnimSlot
ObjectReference[] Eaten
Actor[] TimedActors
Package[] TimedPackages
Float[] TimedEnds
ObjectReference[] ResetRefs
Float[] ResetTimes
Scene[] PlayingScenes
Quest[] PlayingOwners
ObjectReference Property Talker Auto Hidden
{The speaker of the last line in the player's dialogue (TES4Polyfill.PlayerIsInDialogue, the dialogue gate).}
Scene Property Opened Auto Hidden
{The scene the last conversation start opened (TES4Polyfill.OpenConversation), and its speaker (Opener).}
ObjectReference Property Opener Auto Hidden
Quest Property CompanionWheel Auto Hidden
{The New Vegas game plugin's companion wheel (F3NV_CompanionWheel), set as it starts and on each load; None in Fallout 3.}
Float CheckedAt = -1.0
Bool Held
Bool Adding
F3NV_FalloutStandings[] Rollers

Function HearTalks(F3NV_FalloutStandings akStandings)
  {From now on akStandings rolls the Speech challenges of each talk with the player (TalkOpens). Each game's standings quest asks as it starts and on each load.}
  If !Rollers
    Rollers = new F3NV_FalloutStandings[0]
  EndIf
  If Rollers.Find(akStandings) < 0
    Rollers.Add(akStandings)
  EndIf
EndFunction

Function TalkOpens(Actor akSpeaker)
  {A talk of akSpeaker with the player opens: its Speech challenges are rolled (F3NV_FalloutStandings.RollSpeech) while it greets, the talk not waiting.}
  Var[] args = new Var[1]
  args[0] = akSpeaker
  Int i = 0
  While Rollers && i < Rollers.Length
    If Rollers[i]
      Rollers[i].CallFunctionNoWait("RollSpeech", args)
    EndIf
    i += 1
  EndWhile
EndFunction

Function AddForms(FormList[] akLists, Form[] akForms)
  {Add akForms[i] to akLists[i] unless it is in it, one caller at a time: every plugin adds as a new game starts, and lists paired by position (F3NV_FalloutStandings' CrimeFactions, MajorCounts and MinorCounts) must take the plugins in the same order. See docs/fork/fo4_plugin_layout.md#dlc-lists}
  While Adding
    Utility.WaitMenuMode(0.1)
  EndWhile
  Adding = True
  Int i = 0
  While i < akLists.Length
    If akLists[i] && akForms[i] && !akLists[i].HasForm(akForms[i])
      akLists[i].AddForm(akForms[i])
    EndIf
    i += 1
  EndWhile
  Adding = False
EndFunction

Function Talked(ObjectReference akSpeaker)
  {A line in the player's dialogue began, said by akSpeaker; StillTalking asks again, and the F3NV plugin (version 21 and up) is told after Talker is set.}
  Talker = akSpeaker
  CheckedAt = -1.0
  If F4SE.GetPluginVersion("F3NV") >= 21
    F3NV_Busy.Talk(akSpeaker)
  EndIf
EndFunction

Bool Function StillTalking()
  {Whether the player's dialogue goes on (TES4Polyfill.PlayerIsInDialogue), asked again only 0.1 s after the last asking or once a new line began (Talked): the polls' dialogue hold (TES4Polyfill.PlayerTalks).}
  Float now = Utility.GetCurrentRealTime()
  If now >= CheckedAt && now - CheckedAt < 0.1
    Return Held
  EndIf
  CheckedAt = now
  Held = TES4Polyfill.PlayerIsInDialogue()
  Return Held
EndFunction

Bool Function TalkOver(ObjectReference akSpeaker)
  {The gate found akSpeaker's talk over: forgotten, True, unless a newer line's speaker has taken its place.}
  If Talker != akSpeaker
    Return False
  EndIf
  Talker = None
  Return True
EndFunction

Function SayAsked(Int aiChange)
  {A TES4Polyfill.SayWhenFree call began (1) or returned (-1).}
  Asking += aiChange
  If aiChange > 0
    LastAsked = Utility.GetCurrentGameTime()
  EndIf
EndFunction

Bool Function SaysPending(Float afWithinDays)
  {Whether a SayWhenFree call is still running, the last one asked within afWithinDays (a count a save cut short ages out).}
  Return Asking > 0 && Utility.GetCurrentGameTime() - LastAsked < afWithinDays
EndFunction

Function IgnoreCrime(Actor akActor, Bool abIgnore)
  {akActor stops reporting the player's crimes (its crime faction cleared and remembered), or resumes (restored).}
  If !Ignoring
    Ignoring = new Actor[0]
    CrimeFactions = new Faction[0]
  EndIf
  Int i = Ignoring.Find(akActor)
  If abIgnore && i < 0
    If Ignoring.Length >= 128
      Ignoring.Remove(0)
      CrimeFactions.Remove(0)
    EndIf
    Ignoring.Add(akActor)
    CrimeFactions.Add(akActor.GetCrimeFaction())
    akActor.SetCrimeFaction(None)
  ElseIf !abIgnore && i >= 0
    akActor.SetCrimeFaction(CrimeFactions[i])
    Ignoring.Remove(i)
    CrimeFactions.Remove(i)
  EndIf
EndFunction

Function ScenePlays(Scene akScene, Quest akOwner)
  {A converted dialogue scene began (akOwner its quest) or ended (None); the oldest of 128 gives way.
  See: docs/commentary/script_convert.md#unbound-current-scene}
  If !PlayingScenes
    PlayingScenes = new Scene[0]
    PlayingOwners = new Quest[0]
  EndIf
  Int i = PlayingScenes.Find(akScene)
  If i >= 0
    PlayingScenes.Remove(i)
    PlayingOwners.Remove(i)
  EndIf
  If akOwner
    If PlayingScenes.Length >= 128
      PlayingScenes.Remove(0)
      PlayingOwners.Remove(0)
    EndIf
    PlayingScenes.Add(akScene)
    PlayingOwners.Add(akOwner)
  EndIf
EndFunction

Quest Function PlayingOwner(Scene akScene)
  {akScene's quest between its begin and end fragments (ScenePlays), else None.}
  Int i = -1
  If PlayingScenes
    i = PlayingScenes.Find(akScene)
  EndIf
  If i < 0
    Return None
  EndIf
  Return PlayingOwners[i]
EndFunction

Bool Function IgnoresCrime(Actor akActor)
  {Whether akActor ignores crime (IgnoreCrime).}
  Return Ignoring && Ignoring.Find(akActor) >= 0
EndFunction

Function AnimPlayed(ObjectReference akRef, String asGroup, Float afNow, Float afSeconds)
  {akRef began animation asGroup at real time afNow, for afSeconds: its one remembered animation. See docs/fork/fo4_plan_closing_drift.md#g16}
  If !AnimRefs
    AnimRefs = new ObjectReference[0]
    AnimGroups = new String[0]
    AnimStarts = new Float[0]
    AnimEnds = new Float[0]
  EndIf
  Int i = AnimRefs.Find(akRef)
  If i < 0 && AnimRefs.Length < 128
    AnimRefs.Add(akRef)
    AnimGroups.Add(asGroup)
    AnimStarts.Add(afNow)
    AnimEnds.Add(afNow + afSeconds)
    Return
  EndIf
  If i < 0
    i = AnimSlot
    AnimSlot = (AnimSlot + 1) % 128
    AnimRefs[i] = akRef
  EndIf
  AnimGroups[i] = asGroup
  AnimStarts[i] = afNow
  AnimEnds[i] = afNow + afSeconds
EndFunction

Int Function AnimPlaying(ObjectReference akRef, String asGroup, Float afNow)
  {Whether akRef's remembered animation (asGroup, "" any) runs at real time afNow: 1 or 0, -1 when none is remembered.}
  Int i = -1
  If AnimRefs
    i = AnimRefs.Find(akRef)
  EndIf
  If i < 0
    Return -1
  EndIf
  Return ((asGroup == "" || asGroup == AnimGroups[i]) && afNow >= AnimStarts[i] && afNow < AnimEnds[i]) as Int
EndFunction

String Function AnimRunning(ObjectReference akRef, Float afNow)
  {The remembered animation still running on akRef at real time afNow, "" for none. A repeating one runs until another is played, whatever the session: the clock starts over with each.}
  Int i = -1
  If AnimRefs
    i = AnimRefs.Find(akRef)
  EndIf
  If i >= 0 && (AnimEnds[i] >= 500000000.0 || (afNow >= AnimStarts[i] && afNow < AnimEnds[i]))
    Return AnimGroups[i]
  EndIf
  Return ""
EndFunction

Function Ate(ObjectReference akCorpse)
  {The player ate akCorpse (StartCannibal).}
  If !Eaten
    Eaten = new ObjectReference[0]
  EndIf
  If Eaten.Find(akCorpse) < 0
    If Eaten.Length >= 128
      Eaten.Remove(0)
    EndIf
    Eaten.Add(akCorpse)
  EndIf
EndFunction

Bool Function WasEaten(ObjectReference akCorpse)
  {Whether the player ate akCorpse (Ate).}
  Return Eaten && Eaten.Find(akCorpse) >= 0
EndFunction

Function TimePackage(Actor akActor, Package akPackage, Float afEnd)
  {akActor's package akPackage ends at game time afEnd (days), replacing its earlier time. See docs/fork/fo4_plan_closing_drift.md#g16}
  If !TimedActors
    TimedActors = new Actor[0]
    TimedPackages = new Package[0]
    TimedEnds = new Float[0]
  EndIf
  Int i = TimedActors.Find(akActor)
  If i >= 0 || TimedActors.Length >= 128
    If i < 0
      i = 0
    EndIf
    DropTimed(i)
  EndIf
  TimedActors.Add(akActor)
  TimedPackages.Add(akPackage)
  TimedEnds.Add(afEnd)
  WaitForPackage(Utility.GetCurrentGameTime())
EndFunction

Function DropTimed(Int aiIndex)
  TimedActors.Remove(aiIndex)
  TimedPackages.Remove(aiIndex)
  TimedEnds.Remove(aiIndex)
EndFunction

Function WaitForPackage(Float afNow)
  {Wakes at the next timed package's end.}
  Float next = 0.0
  Int i = 0
  While i < TimedEnds.Length
    If next == 0.0 || TimedEnds[i] < next
      next = TimedEnds[i]
    EndIf
    i += 1
  EndWhile
  If next > afNow
    StartTimerGameTime((next - afNow) * 24.0)
  ElseIf next > 0.0
    StartTimerGameTime(0.01)
  EndIf
EndFunction

Event OnTimerGameTime(Int aiTimerID)
  {Each actor still on the package whose time is over chooses a package again.}
  Float now = Utility.GetCurrentGameTime()
  Actor[] over = new Actor[0]
  Package[] ran = new Package[0]
  Int i = TimedActors.Length - 1
  While i >= 0
    If TimedEnds[i] <= now
      over.Add(TimedActors[i])
      ran.Add(TimedPackages[i])
      DropTimed(i)
    EndIf
    i -= 1
  EndWhile
  WaitForPackage(now)
  i = 0
  While i < over.Length
    If over[i] && over[i].GetCurrentPackage() == ran[i]
      TES4Polyfill.EvaluatePackage(over[i])
    EndIf
    i += 1
  EndWhile
EndEvent

Bool Function ResetDue(ObjectReference akContainer, Float afNow)
  {Whether akContainer was not reset in the last game hour before afNow (days); remembers this reset.}
  If !ResetRefs
    ResetRefs = new ObjectReference[0]
    ResetTimes = new Float[0]
  EndIf
  Int i = ResetRefs.Find(akContainer)
  If i >= 0 && afNow >= ResetTimes[i] && afNow - ResetTimes[i] < 0.0417
    Return False
  EndIf
  If i < 0 && ResetRefs.Length >= 128
    i = 0
  EndIf
  If i >= 0
    ResetRefs.Remove(i)
    ResetTimes.Remove(i)
  EndIf
  ResetRefs.Add(akContainer)
  ResetTimes.Add(afNow)
  Return True
EndFunction
