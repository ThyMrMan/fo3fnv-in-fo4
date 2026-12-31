ScriptName F3NV_SpeakerLook extends ObjectReference
{The look of an FNV talking machine (Mr. House's screen, Yes Man, Festus), a reference per body part. FNV's creature was the screen itself, so activating a part activates its unseen speaker, which starts the conversation.
FNV shows the machine's state by its idles, whose clips each part's mesh holds as sequences. The lead part's script plays one on them all: the one a script, a line or a package names (TES4Polyfill.MachineIdle), else the one FNV's idle tree picks.
See: docs/fork/fo4_creature_audit.md#talking-machine-idles}

Actor Property Speaker Auto Const
F3NV_SpeakerLook Property Lead Auto Const
{The part that plays the clips; none on a machine without any.}

Group LeadOnly
  F3NV_SpeakerLook[] Property Parts Auto Const
  Spell Property Rest Auto Const
  {The speaker's ability: while the conditions of row i of the idle tree pass, it adds 2^i to Passing.}
  ActorValue Property Passing Auto Const
  String[] Property RestClips Auto Const
  Float[] Property RestSeconds Auto Const
  {How long a row's clip plays before the tree picks again; 0 until another row is picked.}
  Int[] Property RestAfter Auto Const
  {The rows (bits) one of which must have played last; 0 any.}
  Int[] Property RestTalking Auto Const
  {1 for a row that needs the speaker talking: its clip ends with the talk.}
EndGroup

String Shown
Int Row
Int Last = -1
Float Left
Float Waited
Bool Timed
Bool Talking
String Named
Float NamedSeconds
Float NamedAt

Event OnActivate(ObjectReference akActionRef)
  If Speaker
    Speaker.Activate(akActionRef)
  EndIf
EndEvent

Event OnLoad()
  If Lead
    Lead.PartLoaded(Self)
  EndIf
EndEvent

Function PartLoaded(F3NV_SpeakerLook akPart)
  {On the lead: a loaded part shows its resting clip, so it takes up what the others play; the lead's own load starts the tree over.}
  If akPart == Self
    Shown = ""
    Row = -2
    Left = 0.0
    StartTimer(0.2)
  ElseIf Shown != ""
    akPart.ShowPart(Shown, 0.0)
  EndIf
EndFunction

Function PlayNamed(String asClip, Float afSeconds)
  {On the lead: play asClip, for afSeconds or, at 0, until the tree picks another row. A look not loaded within 5 seconds drops it, as FNV drops an unloaded actor's idle.}
  Named = asClip
  NamedSeconds = afSeconds
  NamedAt = Utility.GetCurrentRealTime()
  Waited = 0.0
  StartTimer(0.01)
EndFunction

Event OnTimer(Int aiTimerID)
  If !Is3DLoaded()
    Return
  EndIf
  If Speaker.IsDead()
    Show("death", 0.0)
    Return
  EndIf
  If Rest && !Speaker.HasSpell(Rest)
    Speaker.AddSpell(Rest, False)
    StartTimer(0.5)
    Return
  EndIf
  Left -= Waited
  Float asked = Utility.GetCurrentRealTime() - NamedAt
  If Named != "" && asked >= 0.0 && asked < 5.0
    Row = Pick()
    Show(Named, NamedSeconds)
  ElseIf Left <= 0.0 || Talking && !Speaker.IsTalking()
    PlayRow(Pick())
  EndIf
  Named = ""
  Waited = 1.0
  If Timed && Left < 1.0
    Waited = Left
  EndIf
  StartTimer(Waited)
EndEvent

Function PlayRow(Int aiRow)
  {Play the clip of row aiRow of the tree, the resting clip for -1; one already playing goes on.}
  If aiRow == Row && !Timed
    Return
  EndIf
  Row = aiRow
  If aiRow < 0
    Show("Idle", 0.0)
  Else
    Show(RestClips[aiRow], RestSeconds[aiRow])
  EndIf
EndFunction

Int Function Pick()
  {The first row of the tree that passes now, as FNV's engine picks; -1 for none.}
  If !Rest
    Return -1
  EndIf
  Int bits = Speaker.GetValue(Passing) as Int
  Bool talks = Speaker.IsTalking()
  Int i = 0
  While i < RestClips.Length
    If HasBit(bits, i) && (talks || RestTalking[i] == 0) && (RestAfter[i] == 0 || Last >= 0 && HasBit(RestAfter[i], Last))
      Return i
    EndIf
    i += 1
  EndWhile
  Return -1
EndFunction

Bool Function HasBit(Int aiBits, Int aiBit)
  Return (aiBits / Math.pow(2.0, aiBit)) as Int % 2 == 1
EndFunction

Function Show(String asClip, Float afSeconds)
  {Start asClip on every part at once; a clip out of the resting one is blended in, as only that one plays beneath the others.}
  If asClip != Shown || afSeconds > 0.0
    Var[] args = new Var[2]
    args[0] = asClip
    args[1] = 0.0
    If Shown == "Idle"
      args[1] = 0.3
    EndIf
    Int i = 0
    While i < Parts.Length
      Parts[i].CallFunctionNoWait("ShowPart", args)
      i += 1
    EndWhile
  EndIf
  Shown = asClip
  Left = afSeconds
  Timed = afSeconds > 0.0
  Last = -1
  If Rest
    Last = RestClips.Find(asClip)
  EndIf
  Talking = Last >= 0 && RestTalking[Last] == 1
EndFunction

Function ShowPart(String asClip, Float afEase)
  {Play asClip on this part; the resting clip on one whose mesh lacks it.}
  If Is3DLoaded() && !PlayGamebryoAnimation(asClip, True, afEase)
    PlayGamebryoAnimation("Idle")
  EndIf
EndFunction
