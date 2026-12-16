ScriptName F3NV_RadioPlaylist extends Quest Conditional
{An FO3/FNV radio station's program on Fallout 4: a scene per step (the topics a line's Choices name), run in turn. A line tells it, as it begins (F3NV_RadioLine), that it was said, its song and the step that follows; a step scene's end fragment (F3NV_RadioScene) starts that step. A step with nothing to say ends the run, and the timer starts the first step again, as RadioFailsafeScript does. Each restart is traced (TES4Radio). FO3/FNV plays a station only while the player hears it, so a program no script started begins and moves on only then (Heard).}

Int Property CurrentSong Auto Conditional
{The song the last line played; each song phase's start condition reads it.}
Int Property Said Auto Conditional
{1 once a line of the current step is said; a step's later topics are tried only while it is 0.}
Int[] Property StepIds Auto Const
{The id in StepFile of every step's scene, in step order, the first step (RadioHello) first.}
String Property StepFile Auto Const
{The plugin that holds the step scenes.}
String[] Property StepFiles Auto Const
{The plugin of each step's scene, in step order, when they are in several (a DLC's program on its game's station quest keeps the game's steps); StepFile is then unused. See docs/fork/fo4_plugin_layout.md#dlc-station-quests}
String[] Property StepTopics Auto Const
{The FO3/FNV EditorID of each step's first topic, in step order: where StartRadioConversation starts.}
Bool Property OnDemand Auto Const
{Only a script starts the program (StartRadioConversation); it neither starts with its quest nor restarts.}
ObjectReference[] Property Receivers Auto Const
{The station's placed receivers: the player hears it through one that is on and within Earshot; an on-demand program switches them on as it starts.}
Activator Property NPCReceiver Auto Const
{A receiver on the station's frequency (an invisible marker) that SetNPCRadio places at an actor: FO3/FNV plays a station through an NPC (Lily's recording, ED-E).}
ObjectReference[] Property Transmitters Auto Const
{Every reference of a station placed more than once (Galaxy News), each held by its own alias after Host: Fallout 4 lists a transmitter only while a running quest's alias holds it. None for a station placed once. See docs/fork/fo4_radio.md#transmitter-aliases}

ObjectReference NPCRadio = None
F3NV_RadioStation Station = None
; The held transmitters that were disabled when last seen (Relist); Tracked once the first Relist has run.
ObjectReference[] Unlisted = None
Bool Tracked = False

Int NextStep = 0
Float Restart = 5.0
Float LineStart = 0.0
Float MinStep = 1.0
; A receiver's sound model (SOMMonoWorldRadio_02500_Jukebox, radio.RECEIVER_OUTPUT) is silent past 2500 units.
Float Earshot = 2500.0

Int HostAlias = 2000

Event OnQuestInit()
  Station = (GetAlias(HostAlias) as ReferenceAlias).GetReference() as F3NV_RadioStation
  If Station
    Station.Playlist = Self
  EndIf
  Unlisted = new ObjectReference[0]
  Tracked = True
  Relist()
  Bind()
  Speaker()
  If !OnDemand
    If Heard()
      Begin()
    EndIf
    StartTimer(Restart)
  EndIf
EndEvent

Event OnTimer(int aiTimerID)
  Relist()
  Bind()
  If !Playing()
    Speaker()
    If Heard()
      Debug.Trace("TES4Radio|" + Utility.GetCurrentRealTime() + "|restart|" + Step(0))
      Begin()
    EndIf
  EndIf
  StartTimer(Restart)
EndEvent

Scene Function Step(Int aiStep)
  {The scene of step aiStep (from 0), looked up as it is used: Fallout 4 holds a quest's scenes only while the quest runs, so a scene property of a station not yet started reads None once a save is loaded.}
  If StepFiles
    Return Game.GetFormFromFile(StepIds[aiStep], StepFiles[aiStep]) as Scene
  EndIf
  Return Game.GetFormFromFile(StepIds[aiStep], StepFile) as Scene
EndFunction

Function Begin()
  {Start the program at its first step.}
  Said = 0
  CurrentSong = 0
  Step(0).Start()
EndFunction

Function StartAt(String asTopic)
  {Start the program at the step whose first topic is asTopic (StartRadioConversation), stopping any step running; an on-demand program switches its receivers on first.}
  int first = StepTopics.Find(asTopic)
  If first < 0
    Debug.Trace("TES4Radio|" + Utility.GetCurrentRealTime() + "|no step|" + asTopic + "|" + Step(0))
    Return
  EndIf
  int i = 0
  While OnDemand && Receivers && i < Receivers.Length
    Receivers[i].SetRadioOn(True)
    i += 1
  EndWhile
  i = 0
  While i < StepIds.Length
    Step(i).Stop()
    i += 1
  EndWhile
  Relist()
  Bind()
  Speaker()
  Said = 0
  CurrentSong = 0
  Step(first).Start()
EndFunction

Function Revive()
  {On every load (F3NV_NewGame): Bind, and the restart timer started again, so a program whose timer a save lost still binds its Transmitters and restarts. See docs/fork/fo4_radio.md#transmitter-aliases}
  Relist()
  Bind()
  If !OnDemand
    StartTimer(Restart)
  EndIf
EndFunction

Function Relist()
  {Fills again each alias (Host, Transmitters) whose reference was disabled when last seen and is enabled now: Fallout 4 lists a transmitter as its alias fills, and one listed while disabled stays unheard once enabled (#174). A program from before this, not yet Tracked, fills again every enabled one once. Every alias on a reference is cleared before any is filled, so its listing count drops to zero. See docs/fork/fo4_radio.md#enabled-later}
  Bool first = !Tracked
  If first
    Unlisted = new ObjectReference[0]
    Tracked = True
  EndIf
  ObjectReference[] held = Held()
  ObjectReference[] ready = new ObjectReference[0]
  int i = 0
  While i < held.Length
    ObjectReference ref = held[i]
    If ref && ref.IsDisabled()
      If Unlisted.Find(ref) < 0
        Unlisted.Add(ref)
      EndIf
    ElseIf ref && (first || Unlisted.Find(ref) >= 0) && ready.Find(ref) < 0
      ready.Add(ref)
    EndIf
    i += 1
  EndWhile
  If !ready.Length
    Return
  EndIf
  i = 0
  While i < held.Length
    If ready.Find(held[i]) >= 0
      (GetAlias(HostAlias + i) as ReferenceAlias).Clear()
    EndIf
    i += 1
  EndWhile
  i = 0
  While i < held.Length
    If ready.Find(held[i]) >= 0
      (GetAlias(HostAlias + i) as ReferenceAlias).ForceRefTo(held[i])
    EndIf
    i += 1
  EndWhile
  i = 0
  While i < ready.Length
    If Unlisted.Find(ready[i]) >= 0
      Unlisted.Remove(Unlisted.Find(ready[i]))
    EndIf
    Debug.Trace("TES4Radio|" + Utility.GetCurrentRealTime() + "|relist|" + ready[i] + "|" + Step(0))
    i += 1
  EndWhile
EndFunction

ObjectReference[] Function Held()
  {The reference each of Host and the Transmitters' aliases holds, in alias order (None for an empty one).}
  int count = 1
  If Transmitters
    count += Transmitters.Length
  EndIf
  ObjectReference[] held = new ObjectReference[0]
  int i = 0
  While i < count
    ReferenceAlias own = GetAlias(HostAlias + i) as ReferenceAlias
    If own
      held.Add(own.GetReference())
    Else
      held.Add(None)
    EndIf
    i += 1
  EndWhile
  Return held
EndFunction

Function Bind()
  {For a station with Transmitters: fills each one's alias still empty (a save from before they existed; traced) and names this program on each, so StartRadioConversation and SetNPCRadio find it from any. See docs/fork/fo4_radio.md#transmitter-aliases}
  int i = 0
  While Transmitters && i < Transmitters.Length
    ReferenceAlias own = GetAlias(HostAlias + 1 + i) as ReferenceAlias
    If own && !own.GetReference()
      own.ForceRefTo(Transmitters[i])
      Debug.Trace("TES4Radio|" + Utility.GetCurrentRealTime() + "|bind|" + Transmitters[i] + "|" + Step(0))
    EndIf
    (Transmitters[i] as F3NV_RadioStation).Playlist = Self
    i += 1
  EndWhile
EndFunction

Function Speaker()
  {For a station with Transmitters, before a step starts: Host, the scene's speaker, moves to the enabled one nearest the player. Fallout 4 plays a step only to receivers that hear its speaker; the others only list the station. See docs/fork/fo4_radio.md#transmitter-aliases}
  ObjectReference player = Game.GetPlayer()
  ObjectReference nearest = None
  Float best = 0.0
  int i = 0
  While Transmitters && i < Transmitters.Length
    If !Transmitters[i].IsDisabled() && (!nearest || Transmitters[i].GetDistance(player) < best)
      nearest = Transmitters[i]
      best = nearest.GetDistance(player)
    EndIf
    i += 1
  EndWhile
  If nearest && nearest != Station
    (GetAlias(HostAlias) as ReferenceAlias).ForceRefTo(nearest)
    Station = nearest as F3NV_RadioStation
  EndIf
EndFunction

Function SetNPCRadio(Actor akActor, Bool abOn)
  {FO3/FNV SetNPCRadio: the station plays at akActor through an NPCReceiver placed there and switched on; off removes it. A new call replaces the last one's.}
  If NPCRadio
    NPCRadio.SetRadioOn(False)
    NPCRadio.Delete()
    NPCRadio = None
  EndIf
  If !abOn || !akActor || !NPCReceiver
    Return
  EndIf
  NPCRadio = akActor.PlaceAtMe(NPCReceiver)
  NPCRadio.SetRadioOn(True)
  Debug.Trace("TES4Radio|" + Utility.GetCurrentRealTime() + "|npc radio|" + akActor + "|" + Step(0))
EndFunction

Bool Function Playing()
  {Whether any step's scene is running.}
  int i = 0
  While i < StepIds.Length
    If Step(i).IsPlaying()
      Return True
    EndIf
    i += 1
  EndWhile
  Return False
EndFunction

Function LineBegan(Int aiSong, Int aiNextStep)
  {A line of the current step began: its song (0 for none) and the step its Choices make (1-based).}
  Said = 1
  CurrentSong = aiSong
  NextStep = aiNextStep
  LineStart = Utility.GetCurrentRealTime()
EndFunction

Function SceneEnded()
  {A step's scene ended: start the step its line chose; nothing when no line was said, or when the step lasted under MinStep (a line with no audio ends at once: the timer restarts, so nothing loops faster than it).}
  If Said == 0
    Return
  EndIf
  Said = 0
  CurrentSong = 0
  If Utility.GetCurrentRealTime() - LineStart < MinStep
    Debug.Trace("TES4Radio|" + LineStart + "|short step|" + Step(0))
    Return
  EndIf
  Speaker()
  If !OnDemand && !Heard()
    Return
  EndIf
  If NextStep > 0 && NextStep <= StepIds.Length
    Step(NextStep - 1).Start()
  EndIf
EndFunction

Bool Function Heard()
  {Whether the player hears the station: its transmitter enabled (SetBroadcastState), and the Pip-Boy listening on its frequency or a receiver of it (placed, or SetNPCRadio's) on within Earshot.}
  If Station && Station.IsDisabled()
    Return False
  ElseIf !Station || Game.IsPlayerListening(Station.Frequency) || Near(NPCRadio)
    Return True
  EndIf
  int i = 0
  While Receivers && i < Receivers.Length
    If Near(Receivers[i])
      Return True
    EndIf
    i += 1
  EndWhile
  Return False
EndFunction

Bool Function Near(ObjectReference akRadio)
  {Whether receiver akRadio is on, in the player's worldspace (or interior cell) and within Earshot of them.}
  Actor player = Game.GetPlayer()
  If !akRadio || !akRadio.IsRadioOn() || akRadio.GetWorldSpace() != player.GetWorldSpace()
    Return False
  EndIf
  Return (akRadio.GetWorldSpace() || akRadio.GetParentCell() == player.GetParentCell()) && player.GetDistance(akRadio) < Earshot
EndFunction
