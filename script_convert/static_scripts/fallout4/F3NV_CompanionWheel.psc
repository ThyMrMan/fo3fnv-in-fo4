ScriptName F3NV_CompanionWheel extends Quest
{FNV's companion wheel on our own movie, F3NV_CompanionWheel.swf: the player activating a teammate opens it in place of a talk. Its toggles turn as FNV's do: the companion says its follower topic as the wheel closes, whose result sets its own variables (FollowerSwitchAggressive also set here, as FNV's engine does); Use Stimpak, Open Inventory, Talk To and Back Up act at once or as it closes. The New Vegas game plugin's quest; every plugin's F3NV_CompanionWheelTable (in Tables) gives its topics and companion scripts. See docs/fork/fo4_pipeline.md#companion-wheel}

String Property MenuName = "F3NV_CompanionWheel" AutoReadOnly Hidden
{The menu's name, also its movie's name under Interface.}
Int Property MenuFlags = 0x800049D AutoReadOnly Hidden
{The casino menu's flags (F3NV_Casino.MenuFlags): F4SE's default without Custom Rendering and Assign Cursor To Renderer.}
Int Property ExtendedFlags = 2 AutoReadOnly Hidden
{F4SE extended flags: drop the cursor when a gamepad is in use.}
Float Property BackUpDistance = 256.0 AutoReadOnly Hidden
{How far Back Up sends the companion from the player (FNV's distance was not read).}

Int Property ButtonAggressive = 0 AutoReadOnly Hidden
{The buttons, in the movie's order, clockwise from the top. FNV's wheel numbers them otherwise (TileOf).}
Int Property ButtonStimpak = 1 AutoReadOnly Hidden
Int Property ButtonWait = 2 AutoReadOnly Hidden
Int Property ButtonInventory = 3 AutoReadOnly Hidden
Int Property ButtonTalk = 4 AutoReadOnly Hidden
Int Property ButtonDistance = 5 AutoReadOnly Hidden
Int Property ButtonBackUp = 6 AutoReadOnly Hidden
Int Property ButtonStyle = 7 AutoReadOnly Hidden

Int Property SayAggressive = 0 AutoReadOnly Hidden
{The topic slots of F3NV_CompanionWheelTable.Slots, the build's companion_wheel.TOPICS: each toggle's on topic, then its off topic.}
Int Property SayPassive = 1 AutoReadOnly Hidden
Int Property SayWait = 2 AutoReadOnly Hidden
Int Property SayLetsGo = 3 AutoReadOnly Hidden
Int Property SayLong = 4 AutoReadOnly Hidden
Int Property SayDefault = 5 AutoReadOnly Hidden
Int Property SayRanged = 6 AutoReadOnly Hidden
Int Property SayMelee = 7 AutoReadOnly Hidden

Int Property HasAggressive = 1 AutoReadOnly Hidden
{F3NV_CompanionWheelTable.Declared's bits, one per toggle, in the toggles' order (Variables).}

FormList Property Tables Auto Const
{Every plugin's wheel table (F3NV_CompanionWheelTable quests); a DLC's adds itself as it starts.}
String[] Property Texts Auto Const
{FNV's wheel words (its sCWheel settings), in the build's companion_wheel.TEXTS order.}
Potion Property Stimpak Auto Const
{The stimpak FNV's Use Stimpak takes from the player.}
Form Property Marker Auto Const
{A marker Back Up places for the companion to walk to.}
ActorValue Property Health Auto Const
ActorValue Property CarryWeight Auto Const
ActorValue[] Property Limbs Auto Const
{The body parts' conditions Use Stimpak restores.}

Actor Companion
ScriptObject CompanionScript
Int CompanionTable
Int CompanionDeclared
Int[] States
Int[] Opening
Int Selected
Int AfterClose = -1
Actor[] Tracked
Actor[] Blocked

; ---- Finding the wheel and the teammates ----

F3NV_CompanionWheel Function Get() Global
  {The game's wheel, which F3NV_State keeps; None in Fallout 3 or before it starts.}
  F3NV_State remembered = TES4Polyfill.SourceState()
  If remembered
    Return remembered.CompanionWheel as F3NV_CompanionWheel
  EndIf
  Return None
EndFunction

Actor Function Chosen()
  {The companion the wheel last opened on; None before it has.}
  Return Companion
EndFunction

Function SetTeammate(Actor akActor, Bool abTeammate) Global
  {FNV's SetPlayerTeammate: the native (no favors: FNV has no command mode), and the wheel told.}
  If !akActor
    Return
  EndIf
  akActor.SetPlayerTeammate(abTeammate, False)
  F3NV_CompanionWheel wheel = Get()
  If wheel
    wheel.Track(akActor, abTeammate)
  EndIf
EndFunction

Bool Function Opened(ObjectReference akTarget, ObjectReference akActionRef) Global
  {TES4_TwoStateActivator.DefaultActivate's question: whether akActionRef activating akTarget opened the wheel, as FNV's default activation of a teammate does.}
  F3NV_CompanionWheel wheel = Get()
  Return wheel && akActionRef == Game.GetPlayer() && wheel.Show(akTarget as Actor)
EndFunction

Event OnInit()
  Loaded()
EndEvent

Function Loaded()
  {Started or a save loaded: be the wheel F3NV_State names, register the menu again (F4SE forgets it), and follow the teammates a save from before the wheel already has.}
  F3NV_State remembered = TES4Polyfill.SourceState()
  If remembered
    remembered.CompanionWheel = Self
  EndIf
  Register()
  Actor[] followers = Game.GetPlayerFollowers()
  Int i = 0
  While followers && i < followers.Length
    If followers[i].IsPlayerTeammate()
      Track(followers[i], True)
    EndIf
    i += 1
  EndWhile
EndFunction

Actor[] Function Following()
  {The teammates the wheel follows, one told to wait included; None before the first.}
  Return Tracked
EndFunction

Function Track(Actor akActor, Bool abTeammate)
  {Follow teammate akActor: activating it reaches the wheel. One whose own script takes its activation (blocked) reaches it through that script's DefaultActivate; any other is blocked here and heard (OnActivate). Let go when it leaves.}
  If !Tracked
    Tracked = new Actor[0]
    Blocked = new Actor[0]
  EndIf
  Int at = Tracked.Find(akActor)
  If abTeammate && at < 0
    Tracked.Add(akActor)
    If !akActor.IsActivationBlocked()
      akActor.BlockActivation(True)
      Blocked.Add(akActor)
      RegisterForRemoteEvent(akActor, "OnActivate")
    EndIf
  ElseIf !abTeammate && at >= 0
    Tracked.Remove(at)
    at = Blocked.Find(akActor)
    If at >= 0
      akActor.BlockActivation(False)
      UnregisterForRemoteEvent(akActor, "OnActivate")
      Blocked.Remove(at)
    EndIf
  EndIf
EndFunction

Event ObjectReference.OnActivate(ObjectReference akSender, ObjectReference akActionRef)
  {A teammate we blocked was activated: the wheel, else its default activation.}
  If !Opened(akSender, akActionRef)
    akSender.Activate(akActionRef, True)
  EndIf
EndEvent

; ---- The menu ----

Function Register()
  {Register the menu with F4SE and its events, each once (as F3NV_RecipeMenu.Register).}
  If !UI.IsMenuRegistered(MenuName)
    UI:MenuData data = new UI:MenuData
    data.menuFlags = MenuFlags
    data.extendedFlags = ExtendedFlags
    UI.RegisterCustomMenu(MenuName, MenuName, "root1", data)
  EndIf
  UnregisterForMenuOpenCloseEvent(MenuName)
  UnregisterForExternalEvent("F3NV_WheelPick")
  UnregisterForExternalEvent("F3NV_WheelClose")
  RegisterForMenuOpenCloseEvent(MenuName)
  RegisterForExternalEvent("F3NV_WheelPick", "OnMenuPick")
  RegisterForExternalEvent("F3NV_WheelClose", "OnMenuClose")
EndFunction

Bool Function Show(Actor akCompanion)
  {Open the wheel on akCompanion: a living teammate not hostile to the player (FNV's test), while no wheel is open.}
  Actor player = Game.GetPlayer()
  If !akCompanion || !akCompanion.IsPlayerTeammate() || akCompanion.IsDead() || akCompanion.IsHostileToActor(player) \
     || UI.IsMenuOpen(MenuName)
    Return False
  EndIf
  Companion = akCompanion
  FindScript()
  States = Variables()
  Opening = Variables()
  Selected = 0
  AfterClose = -1
  Register()
  UI.OpenMenu(MenuName)
  Return True
EndFunction

Event OnMenuOpenCloseEvent(String asMenuName, Bool abOpening)
  If asMenuName != MenuName
    Return
  ElseIf abOpening
    Send()
  Else
    Closed()
  EndIf
EndEvent

Function OnMenuClose()
  UI.CloseMenu(MenuName)
EndFunction

Int Function TileOf(Int aiButton)
  {The tile id FNV's companion wheel menu gives aiButton.}
  If aiButton == ButtonInventory
    Return 6
  ElseIf aiButton == ButtonTalk
    Return 3
  ElseIf aiButton == ButtonBackUp
    Return 4
  EndIf
  Return aiButton
EndFunction

Function SendClick(Int aiButton)
  {Tell JIP LN's menu click handlers of aiButton, as FNV's menu 1075 and tile. See: docs/fork/nvse_script_language.md#menu-clicks}
  Int tile = TileOf(aiButton)
  String[] names = new String[8]
  names[0] = "CWM_Button_Aggressive_Passive"
  names[1] = "CWM_Button_Use_Stim"
  names[2] = "CWM_Button_Stay_Follow"
  names[3] = "CWM_Button_Talk_To"
  names[4] = "CWM_Button_Back_Up"
  names[5] = "CWM_Button_Near_Far"
  names[6] = "CWM_Button_Open_Inventory"
  names[7] = "CWM_Button_Ranged_Melee"
  Var[] args = new Var[3]
  args[0] = 1075
  args[1] = tile
  args[2] = names[tile]
  TES4Polyfill.DispatchEvent("MenuClick:1075:" + tile, args)
EndFunction

Function OnMenuPick(Int aiButton)
  {A button picked: a toggle turns (said as the wheel closes), Use Stimpak acts now; the rest close the wheel and act then.}
  SendClick(aiButton)
  Selected = aiButton
  If aiButton == ButtonStimpak
    UseStimpak()
  ElseIf aiButton == ButtonInventory || aiButton == ButtonTalk || aiButton == ButtonBackUp
    AfterClose = aiButton
    UI.CloseMenu(MenuName)
    Return
  Else
    Int toggle = ToggleOf(aiButton)
    States[toggle] = 1 - States[toggle]
    If toggle == 0
      SetVariable("FollowerSwitchAggressive", States[0])
    EndIf
  EndIf
  Send()
EndFunction

Function Send()
  {Hand the open menu the wheel: the hub's words, each button's label, note and dimness, the selected button.}
  Var[] args = new Var[5]
  Var[] hub = new Var[4]
  hub[0] = Texts[0]
  hub[1] = Companion.GetDisplayName()
  hub[2] = Texts[13]
  hub[3] = Texts[14]
  Var[] dims = new Var[8]
  Int i = 0
  While i < dims.Length
    dims[i] = i == ButtonStimpak && Player().GetItemCount(Stimpak) == 0
    i += 1
  EndWhile
  args[0] = Utility.VarArrayToVar(hub)
  args[1] = Utility.VarArrayToVar(Labels())
  args[2] = Utility.VarArrayToVar(Notes())
  args[3] = Utility.VarArrayToVar(dims)
  args[4] = Selected
  CRUI_Framework.Invoke(MenuName, "root1.Open", args)
EndFunction

Function Closed()
  {The wheel closed: each toggle turned since it opened has its topic said, then the closing button acts.}
  Int toggle = 0
  While States && toggle < States.Length
    If States[toggle] != Opening[toggle]
      Say(2 * toggle + 1 - States[toggle])
    EndIf
    toggle += 1
  EndWhile
  If AfterClose == ButtonInventory
    Companion.OpenInventory(True)
  ElseIf AfterClose == ButtonTalk
    Companion.Activate(Player(), True)
  ElseIf AfterClose == ButtonBackUp
    BackUp()
  EndIf
  AfterClose = -1
EndFunction

; ---- What the buttons show ----

Var[] Function Labels()
  {Each button's label, a toggle's naming what picking it does: FNV's sCWheel words in TEXTS order.}
  Var[] out = new Var[8]
  out[ButtonAggressive] = Texts[1 + States[0]]
  out[ButtonStimpak] = Texts[3]
  out[ButtonWait] = Texts[4 + States[1]]
  out[ButtonInventory] = Texts[6]
  out[ButtonTalk] = Texts[7]
  out[ButtonDistance] = Texts[8 + States[2]]
  out[ButtonBackUp] = Texts[10]
  out[ButtonStyle] = Texts[11 + States[3]]
  Return out
EndFunction

Var[] Function Notes()
  {What the hub shows for a button: the health and the player's stimpaks, the carried weight, the weapon in hand.}
  Var[] out = new Var[8]
  Int i = 0
  While i < out.Length
    out[i] = ""
    i += 1
  EndWhile
  out[ButtonStimpak] = Health.GetName() + " " + (Companion.GetValue(Health) as Int) + "/" \
                       + (Companion.GetBaseValue(Health) as Int) + "   " + Stimpak.GetName() + " (" \
                       + Player().GetItemCount(Stimpak) + ")"
  out[ButtonInventory] = CarryWeight.GetName() + " " + (Companion.GetInventoryWeight() as Int) + "/" \
                         + (Companion.GetValue(CarryWeight) as Int)
  Weapon held = Companion.GetEquippedWeapon()
  If held
    out[ButtonStyle] = held.GetName()
  EndIf
  Return out
EndFunction

; ---- The companion's variables ----

Int Function ToggleOf(Int aiButton)
  {The toggle a button turns, in Variables' order.}
  If aiButton == ButtonAggressive
    Return 0
  ElseIf aiButton == ButtonWait
    Return 1
  ElseIf aiButton == ButtonDistance
    Return 2
  EndIf
  Return 3
EndFunction

String Function VariableOf(Int aiToggle)
  {The companion script variable toggle aiToggle shows, as FNV's wheel reads it.}
  If aiToggle == 0
    Return "FollowerSwitchAggressive"
  ElseIf aiToggle == 1
    Return "Waiting"
  ElseIf aiToggle == 2
    Return "IsFollowingLong"
  EndIf
  Return "CombatStyleRanged"
EndFunction

Function FindScript()
  {The companion's converted script among the tables' (CastAs), its table's place in Tables, and the variables it declares; None and -1 for none.}
  CompanionScript = None
  CompanionTable = -1
  CompanionDeclared = 0
  Int t = 0
  While !CompanionScript && t < Tables.GetSize()
    F3NV_CompanionWheelTable table = Tables.GetAt(t) as F3NV_CompanionWheelTable
    String[] names = None
    If table
      names = table.Scripts
    EndIf
    Int i = 0
    While names && !CompanionScript && i < names.Length
      CompanionScript = Companion.CastAs(names[i])
      CompanionDeclared = table.Declared[i]
      i += 1
    EndWhile
    If CompanionScript && CompanionTable < 0
      CompanionTable = t
    EndIf
    t += 1
  EndWhile
EndFunction

Int[] Function Variables()
  {The toggles' variables now, 1 or 0 (0 for one the companion's script lacks).}
  Int[] out = new Int[4]
  Int toggle = 0
  While toggle < 4
    If CompanionScript && Math.LogicalAnd(CompanionDeclared, Math.LeftShift(HasAggressive, toggle))
      out[toggle] = (CompanionScript.GetPropertyValue(VariableOf(toggle)) as Int == 1) as Int
    EndIf
    toggle += 1
  EndWhile
  Return out
EndFunction

Function SetVariable(String asName, Int aiValue)
  {Set the companion script's variable asName, when it has one (FollowerSwitchAggressive: the one FNV's engine writes).}
  If CompanionScript && Math.LogicalAnd(CompanionDeclared, HasAggressive)
    CompanionScript.SetPropertyValue(asName, aiValue)
  EndIf
EndFunction

; ---- What the buttons do ----

Function Say(Int aiSlot)
  {The companion says the wheel topic in slot aiSlot (FNV's wheel plays the topic's matching line and runs its result): the topic of the table with its script, else the first of the others' with a line for it. A topic without one holds the companion about 2 s, when another order is dropped. See docs/fork/fo4_pipeline.md#companion-wheel}
  Bool said = CompanionTable >= 0 && SayFrom(CompanionTable, aiSlot)
  Int t = 0
  While !said && t < Tables.GetSize()
    said = t != CompanionTable && SayFrom(t, aiSlot)
    t += 1
  EndWhile
EndFunction

Bool Function SayFrom(Int aiTable, Int aiSlot)
  {The companion says table aiTable's topics of slot aiSlot until a line begins; whether one did.}
  F3NV_CompanionWheelTable table = Tables.GetAt(aiTable) as F3NV_CompanionWheelTable
  Bool began = False
  Int i = -1
  If table && table.Slots
    i = table.Slots.Find(aiSlot)
  EndIf
  While i >= 0 && !began
    Topic said = Game.GetFormFromFile(table.TopicIds[i], table.TopicFiles[i]) as Topic
    If said
      TES4Polyfill.SayWhenFree(Companion, said, Player())
      began = TES4Polyfill.SayBegan(Companion)
    EndIf
    i = NextOf(table, aiSlot, i + 1)
  EndWhile
  Return began
EndFunction

Int Function NextOf(F3NV_CompanionWheelTable akTable, Int aiSlot, Int aiFrom)
  {The next topic of slot aiSlot in akTable from aiFrom on; -1 for none.}
  If aiFrom >= akTable.Slots.Length
    Return -1
  EndIf
  Return akTable.Slots.Find(aiSlot, aiFrom)
EndFunction

Function UseStimpak()
  {FNV's Use Stimpak: hurt or with a part crippled, the companion takes one of the player's stimpaks (using it when hurt) and every part is restored.}
  Actor player = Player()
  If player.GetItemCount(Stimpak) == 0
    Return
  EndIf
  Bool hurt = Companion.GetValuePercentage(Health) < 1.0
  Bool crippled = False
  Int i = 0
  While i < Limbs.Length
    crippled = crippled || Companion.GetValue(Limbs[i]) <= 0.0
    i += 1
  EndWhile
  If !hurt && !crippled
    Return
  ElseIf hurt
    player.RemoveItem(Stimpak, 1, True, Companion)
    Companion.EquipItem(Stimpak, False, True)
  Else
    player.RemoveItem(Stimpak, 1, True)
  EndIf
  i = 0
  While i < Limbs.Length
    Companion.RestoreValue(Limbs[i], 100.0)
    i += 1
  EndWhile
EndFunction

Function BackUp()
  {FNV's Back Up: the companion walks BackUpDistance on, away from the player.}
  Actor player = Player()
  Float dx = Companion.GetPositionX() - player.GetPositionX()
  Float dy = Companion.GetPositionY() - player.GetPositionY()
  Float apart = Math.Sqrt(dx * dx + dy * dy)
  If apart < 1.0
    dx = Math.Sin(player.GetAngleZ())
    dy = Math.Cos(player.GetAngleZ())
    apart = 1.0
  EndIf
  ObjectReference spot = Companion.PlaceAtMe(Marker)
  spot.SetPosition(Companion.GetPositionX() + dx / apart * BackUpDistance, \
                   Companion.GetPositionY() + dy / apart * BackUpDistance, Companion.GetPositionZ())
  Companion.PathToReference(spot, 0.5)
  spot.Delete()
EndFunction

Actor Function Player()
  Return Game.GetPlayer()
EndFunction
