ScriptName F3NV_ChallengeSource extends Quest Const
{One plugin's FNV challenges, on a start-game quest of that plugin (the game's own challenges quest holds the game's). Each counts its event into its progress actor value on the player (Rows), shows it through its state global (States) and casts its reward on completion; the states are F3NV_Challenges'. On start it adds itself to Sources, the game's registry, whose F3NV_Challenges hands every event to each plugin's challenges. See docs/fork/fo4_pipeline.md#challenges}

ActorValue[] Property Rows Auto Const
GlobalVariable[] Property States Auto Const
String[] Property Names Auto Const
Int[] Property Events Auto Const
Int[] Property Thresholds Auto Const
Int[] Property Intervals Auto Const
Int[] Property Recurring Auto Const
Int[] Property Groups Auto Const
{The stat group a stat or marker challenge counts (-1: none), numbered as F3NV_Challenges' StatGroups.}
FormList[] Property Weapons Auto Const
{The weapons a kill or hit must be made with (None: any).}
ActorValue[] Property Limbs Auto Const
{The condition of the limb a hit must strike or cripple (None: any).}
FormList[] Property Victims Auto Const
FormList[] Property Items Auto Const
{The items a use, acquire or craft must be of (None: any); a discovery challenge's list of map markers.}
ObjectReference[] Property Markers Auto Const
Spell[] Property Rewards Auto Const
Form[] Property HealItems Auto Const
{This plugin's stimpaks and food; parallel: what each heals outside Hardcore mode and in it, and whether it is food.}
Int[] Property Heals Auto Const
Int[] Property HardcoreHeals Auto Const
Int[] Property HealFood Auto Const
FormList Property Sources Auto Const
{The game's registry of every plugin's challenges.}
Quest Property Hub Auto Const
{The game's challenges quest (F3NV_Challenges).}
FormList Property TabRows Auto Const
FormList Property TabShown Auto Const
{The game's CHALLENGES tab lists (rows and their state globals, parallel); a plugin's challenges are added to them.}

Event OnQuestInit()
  If Sources.Find(Self) < 0
    Sources.AddForm(Self)
  EndIf
  F3NV_Challenges counter = Hub as F3NV_Challenges
  If counter
    counter.RefreshFilters()
  EndIf
  Int i = 0
  While i < Rows.Length
    If !TabRows.HasForm(Rows[i])
      TabRows.AddForm(Rows[i])
      TabShown.AddForm(States[i])
    EndIf
    i += 1
  EndWhile
EndEvent

Int Function HealOf(Int i, Bool abHardcore)
  {What healing item i heals.}
  If abHardcore
    Return HardcoreHeals[i]
  EndIf
  Return Heals[i]
EndFunction

Function Note(Int aiEvent, Int aiGroup, Int aiAmount, Actor akVictim, Form akItem, Form akHeld, ActorValue akLimb = None)
  {Add aiAmount to every challenge here counting aiEvent (a stat event: of group aiGroup) whose filters match akHeld, akVictim, akItem and akLimb.}
  F3NV_Challenges counter = Hub as F3NV_Challenges
  Int i = Events.Find(aiEvent)
  While i >= 0
    If (aiEvent != counter.StatEvent || Groups[i] == aiGroup) && OnLimb(i, akLimb) && Matches(i, akHeld, akVictim, akItem)
      Add(i, aiAmount)
    EndIf
    i = FindAfter(aiEvent, i)
  EndWhile
EndFunction

Int Function FindAfter(Int aiEvent, Int i)
  {The next index after i whose event is aiEvent, else -1 (Find logs an error when its start is past the end).}
  If i + 1 >= Events.Length
    Return -1
  EndIf
  Return Events.Find(aiEvent, i + 1)
EndFunction

Bool Function Matches(Int i, Form akHeld, Actor akVictim, Form akItem)
  {Whether challenge i's weapon, victim and item lists (None: any) hold akHeld, akVictim's base and akItem.}
  Return (!Weapons[i] || Holds(Weapons[i], akHeld)) && Fits(i, akVictim, akItem)
EndFunction

Bool Function OnLimb(Int i, ActorValue akLimb)
  {Whether challenge i counts hits on akLimb (a build from before limbs has no Limbs).}
  Return !Limbs || !Limbs[i] || Limbs[i] == akLimb
EndFunction

Bool Function Holds(FormList akList, Form akHeld)
  {Whether akList holds akHeld: a weapon, or one of an explosion's list of weapons.}
  FormList blast = akHeld as FormList
  If !blast
    Return akList.HasForm(akHeld)
  EndIf
  Int k = 0
  While k < blast.GetSize()
    If akList.HasForm(blast.GetAt(k))
      Return True
    EndIf
    k += 1
  EndWhile
  Return False
EndFunction

Bool Function Fits(Int i, Actor akVictim, Form akItem)
  {Whether challenge i's victim and item lists (None: any) hold akVictim's base and akItem.}
  If Items[i] && !Items[i].HasForm(akItem)
    Return False
  EndIf
  Return !Victims[i] || (akVictim && (Victims[i].HasForm(akVictim.GetLeveledActorBase()) || Victims[i].HasForm(akVictim.GetActorBase())))
EndFunction

Function CheckMarkers()
  {Bring each discovery challenge here up to the map markers of its own the player can now travel to.}
  Actor player = Game.GetPlayer()
  Int i = Events.Find((Hub as F3NV_Challenges).MarkerEvent)
  While i >= 0
    Int more = Reached(i) - player.GetValue(Rows[i]) as Int
    If more > 0
      Add(i, more)
    EndIf
    i = FindAfter((Hub as F3NV_Challenges).MarkerEvent, i)
  EndWhile
EndFunction

Int Function Reached(Int i)
  {How many of discovery challenge i's map markers (its one, or its list's) the player can travel to.}
  If Markers[i]
    Return Markers[i].CanFastTravelToMarker() as Int
  EndIf
  Int found = 0
  Int k = 0
  While Items[i] && k < Items[i].GetSize()
    ObjectReference marker = Items[i].GetAt(k) as ObjectReference
    If marker && marker.CanFastTravelToMarker()
      found += 1
    EndIf
    k += 1
  EndWhile
  Return found
EndFunction

Function AddScripted(GlobalVariable akState, Int aiAmount)
  {Add aiAmount to the challenge here whose state global is akState, if any.}
  Int i = States.Find(akState)
  If i >= 0
    Add(i, aiAmount)
  EndIf
EndFunction

Function Add(Int i, Int aiAmount)
  {Add aiAmount to challenge i's progress unless it is locked or done; show it, report progress when it lands on a multiple of the interval (as FNV) and complete it at each threshold (once unless recurring).}
  Float level = States[i].GetValue()
  Actor player = Game.GetPlayer()
  Int before = player.GetValue(Rows[i]) as Int
  Int goal = Thresholds[i]
  Bool repeats = Recurring[i] && level != 2 && level != 4
  If level < 0 || (!repeats && before >= goal)
    Return
  EndIf
  Int after = before + aiAmount
  If !repeats && after > goal
    after = goal
  EndIf
  player.SetValue(Rows[i], after as Float)
  If level == 0
    States[i].SetValue(1)
  EndIf
  Int done = 0
  If goal > 0
    done = after / goal - before / goal
  EndIf
  If done > 0
    While done > 0
      Complete(i)
      done -= 1
    EndWhile
  ElseIf after > before && after % Every(i) == 0
    Int shown = after
    If repeats && goal > 0
      shown = after % goal
    EndIf
    Debug.Notification((Hub as F3NV_Challenges).ProgressText + ": " + Names[i] + " " + shown + "/" + goal)
  EndIf
EndFunction

Int Function Every(Int i)
  {How often challenge i reports progress: its interval, FNV's 100 when that is 0.}
  If Intervals[i] > 0
    Return Intervals[i]
  EndIf
  Return 100
EndFunction

Function Complete(Int i)
  {Mark challenge i completed (state 1 or 2 becomes 3 or 4), report it, cast its reward on the player and count it for every plugin's challenges counting completions.}
  F3NV_Challenges counter = Hub as F3NV_Challenges
  Float level = States[i].GetValue()
  If level == 1 || level == 2
    States[i].SetValue(level + 2)
  EndIf
  Debug.Notification(counter.CompletedText + ": " + Names[i])
  If TES4Polyfill.Tracing()
    TES4Polyfill.TraceWrite("challenge", Names[i] + "|completed|reward " + Rewards[i])
  EndIf
  If Rewards[i]
    Rewards[i].Cast(Game.GetPlayer(), Game.GetPlayer())
  EndIf
  counter.Note(counter.CompletedEvent, -1, 1, None, None)
EndFunction
