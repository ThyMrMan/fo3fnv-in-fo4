ScriptName F3NV_QuestItemReleases extends Quest
{One plugin's quest items whose quests let go of them, on a start-game quest of that plugin. In a game saved before F3NV.dll had SetQuestObject the release did nothing and its script does not run again, so on each load every item whose row the save proves is released. Rows are parallel. See docs/fork/fo4_pipeline.md#quest-item-releases}

Form[] Property Items Auto Const
Int[] Property Kinds Auto Const
{What proves the release ran: 0 stage done, 1 objective completed, 2 script variable's value, 3 quest completed, 4 actor killed.}
Form[] Property Owners Auto Const
{The quest; for kind 2 the quest or placed reference; for kind 4 the actor's base.}
Float[] Property Numbers Auto Const
{The stage, objective or value.}
String[] Property Scripts Auto Const
{Kind 2: the script holding the variable, and its property.}
String[] Property Variables Auto Const

Event OnQuestInit()
  RegisterForRemoteEvent(Game.GetPlayer(), "OnPlayerLoadGame")
  Release()
EndEvent

Event Actor.OnPlayerLoadGame(Actor akSender)
  Release()
EndEvent

Function Release()
  {Release every item still a quest item whose row is proven; one a script set since the DLL had the command stays.}
  If F4SE.GetPluginVersion("F3NV") < 19
    Return
  EndIf
  Int i = 0
  While i < Items.Length
    If F3NV_Extender.IsQuestItem(Items[i]) && Proven(i)
      F3NV_Extender.ReleaseQuestItem(Items[i])
    EndIf
    i += 1
  EndWhile
EndFunction

Bool Function Proven(Int i)
  {Whether the save shows row i's release ran.}
  Int kind = Kinds[i]
  If !Owners[i]
    Return False
  ElseIf kind == 4
    ActorBase killed = Owners[i] as ActorBase
    Return killed && killed.GetDeadCount() > 0
  ElseIf kind == 2
    ScriptObject holder = Owners[i].CastAs(Scripts[i])
    Return holder && (holder.GetPropertyValue(Variables[i]) as Float) == Numbers[i]
  EndIf
  Quest owner = Owners[i] as Quest
  If !owner
    Return False
  ElseIf kind == 0
    Return owner.IsStageDone(Numbers[i] as Int)
  ElseIf kind == 1
    Return owner.IsObjectiveCompleted(Numbers[i] as Int)
  EndIf
  Return owner.IsCompleted()
EndFunction
