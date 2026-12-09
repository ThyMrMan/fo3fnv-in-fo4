ScriptName F3NV_FalloutStandingsPlayer extends ReferenceAlias Hidden
{On the player: tells F3NV_FalloutStandings about every item taken (a theft costs karma), the container menu opening and closing, every load, and every change of location (the NPCs there get their dispositions and crime counts, as they also do on each load).}

Event OnAliasInit()
  Listen()
EndEvent

Event OnPlayerLoadGame()
  Listen()
EndEvent

Function Listen()
  {Hear every item and the container menu; no container visit is under way after a load.}
  AddInventoryEventFilter(None)
  RegisterForMenuOpenCloseEvent("ContainerMenu")
  Standings().MenuChanged(False)
  Standings().Refresh()
EndFunction

Event OnLocationChange(Location akOldLoc, Location akNewLoc)
  Standings().Refresh()
EndEvent

Event OnMenuOpenCloseEvent(String asMenuName, Bool abOpening)
  If !abOpening
    Utility.Wait(0.5)
  EndIf
  Standings().MenuChanged(abOpening || UI.IsMenuOpen(asMenuName))
EndEvent

Event OnItemAdded(Form akBaseItem, int aiItemCount, ObjectReference akItemReference, ObjectReference akSourceContainer)
  Standings().NoteItem(akBaseItem, aiItemCount, akSourceContainer)
EndEvent

F3NV_FalloutStandings Function Standings()
  {The standings quest.}
  Return GetOwningQuest() as F3NV_FalloutStandings
EndFunction
