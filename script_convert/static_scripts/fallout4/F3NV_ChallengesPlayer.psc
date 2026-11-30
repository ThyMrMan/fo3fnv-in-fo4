ScriptName F3NV_ChallengesPlayer extends ReferenceAlias Hidden
{The player's alias on the challenges quest: hands F3NV_Challenges the player's kills, the potions and chems used, the player's limbs crippled, and the caps that change hands in the barter menu. See docs/fork/fo4_pipeline.md#challenges}

Bool Bartering

Event OnAliasInit()
  Listen()
EndEvent

Event OnPlayerLoadGame()
  Listen()
EndEvent

Function Listen()
  {Hear the barter menu and the player's caps.}
  Bartering = False
  RegisterForMenuOpenCloseEvent("BarterMenu")
  RemoveAllInventoryEventFilters()
  AddInventoryEventFilter(Game.GetCaps())
EndFunction

Event OnMenuOpenCloseEvent(String asMenuName, Bool abOpening)
  If !abOpening
    Utility.Wait(0.5)
  EndIf
  Bartering = abOpening || UI.IsMenuOpen("BarterMenu")
EndEvent

Event OnItemAdded(Form akBaseItem, Int aiItemCount, ObjectReference akItemReference, ObjectReference akSourceContainer)
  Traded(aiItemCount)
EndEvent

Event OnItemRemoved(Form akBaseItem, Int aiItemCount, ObjectReference akItemReference, ObjectReference akDestContainer)
  Traded(aiItemCount)
EndEvent

Function Traded(Int aiCaps)
  {aiCaps changed hands: FNV's Barter Amount Traded when in the barter menu (each deal's net caps, either way).}
  If Bartering
    Challenges().CountGame("Barter Amount Traded", aiCaps)
  EndIf
EndFunction

Event OnKill(Actor akVictim)
  Challenges().Killed(akVictim)
EndEvent

Event OnItemEquipped(Form akBaseObject, ObjectReference akReference)
  If akBaseObject as Potion
    Challenges().Note(2, -1, 1, None, akBaseObject)
    Challenges().Healed(akBaseObject)
  EndIf
EndEvent

Event OnCripple(ActorValue akActorValue, Bool abCrippled)
  If abCrippled
    Challenges().Note(4, -1, 1, None, None)
  EndIf
EndEvent

F3NV_Challenges Function Challenges()
  {The challenges quest.}
  Return GetOwningQuest() as F3NV_Challenges
EndFunction
