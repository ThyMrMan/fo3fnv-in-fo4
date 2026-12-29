ScriptName F3NV_FalloutStandingsPlayer extends ReferenceAlias Hidden
{On the player: tells F3NV_FalloutStandings about every item taken (a theft costs karma), each talk that opens (its Speech challenges roll), the container menu opening and closing, the lock, terminal and container menus closing (a lock, terminal or pocket picked costs it too), every load, and every change of location (the NPCs there get their dispositions and crime counts, as they also do on each load).}

Event OnAliasInit()
  Listen()
EndEvent

Event OnPlayerLoadGame()
  Listen()
EndEvent

Function Listen()
  {Hear every item and the container, lock and terminal menus; no container visit is under way after a load.}
  AddInventoryEventFilter(None)
  RegisterForMenuOpenCloseEvent("ContainerMenu")
  RegisterForMenuOpenCloseEvent("LockpickingMenu")
  RegisterForMenuOpenCloseEvent("TerminalMenu")
  Standings().MenuChanged(False)
  Standings().Refresh()
  TES4Polyfill.SourceState().HearTalks(Standings())
EndFunction

Event OnLocationChange(Location akOldLoc, Location akNewLoc)
  Standings().Refresh()
EndEvent

Event OnMenuOpenCloseEvent(String asMenuName, Bool abOpening)
  If !abOpening
    Standings().ChargeWronged()
    Utility.Wait(0.5)
  EndIf
  If asMenuName == "ContainerMenu"
    Standings().MenuChanged(abOpening || UI.IsMenuOpen(asMenuName))
  EndIf
EndEvent

Event OnItemAdded(Form akBaseItem, int aiItemCount, ObjectReference akItemReference, ObjectReference akSourceContainer)
  Standings().NoteItem(akBaseItem, aiItemCount, akSourceContainer)
EndEvent

F3NV_FalloutStandings Function Standings()
  {The standings quest.}
  Return GetOwningQuest() as F3NV_FalloutStandings
EndFunction
