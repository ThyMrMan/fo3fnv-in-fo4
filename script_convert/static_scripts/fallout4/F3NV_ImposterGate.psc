ScriptName F3NV_ImposterGate extends ActiveMagicEffect Hidden
{FNV's region imposters on Fallout 4: FNV shows a region imposter only while the player stands in a region whose imposter list names it. Each group of such references gets a player ability of three effects: Show is active at night while the player is in one of its regions, the others by day or while in none; each enables or disables the group as it starts. A group whose references had an enable parent in FNV also follows that parent while its Show effect is active. See docs/fork/fo4_pipeline.md#distant-lights}

ObjectReference[] Property Cards Auto Const
{The imposter references the effect shows or hides.}
Bool Property Show Auto Const
{True: enable them; false: disable them.}
ObjectReference Property EnableParent Auto Const
{The references' FNV enable parent, on a Show effect; None for none.}
Bool Property Opposite Auto Const
{True: the references show while EnableParent is disabled, not enabled.}
Float Property Interval = 5.0 Auto Const
{Seconds between looks at EnableParent.}

bool shown
bool active

Event OnEffectStart(Actor akTarget, Actor akCaster)
  SetShown(Show && ParentShows())
  if EnableParent
    active = true
    StartTimer(Interval)
  endif
EndEvent

Event OnTimer(int aiTimerID)
  if !active
    return
  endif
  bool now = ParentShows()
  if now != shown
    SetShown(now)
  endif
  StartTimer(Interval)
EndEvent

Event OnEffectFinish(Actor akTarget, Actor akCaster)
  active = false
  CancelTimer()
EndEvent

bool Function ParentShows()
  {Whether EnableParent is in the state that shows the references; true without one.}
  return !EnableParent || EnableParent.IsDisabled() == Opposite
EndFunction

Function SetShown(bool abShown)
  {Enable or disable every reference; one enabled goes on with the animation a script started on it.}
  shown = abShown
  int i = 0
  while i < Cards.Length
    if abShown
      Cards[i].Enable()
      TES4Polyfill.ResumeAnim(Cards[i])
    else
      Cards[i].Disable()
    endif
    i += 1
  endwhile
EndFunction
