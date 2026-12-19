ScriptName F3NV_RecipeMenu extends Quest
{FNV's recipe menu (ShowRecipeMenu <category>) on our own movie, F3NV_RecipeMenu.swf, opened where the player stands: the category's recipes from every plugin's table (F3NV_RecipeTable, in Tables) whose conditions pass, each with its skill requirement met or not and the ingredients the player holds; the player picks one and how many, and it is made. See docs/fork/fo4_crafting_plan.md#built}

String Property MenuName = "F3NV_RecipeMenu" AutoReadOnly Hidden
{The menu's name, also its movie's name under Interface.}
Int Property MenuFlags = 0x800049D AutoReadOnly Hidden
{The casino menu's flags (F3NV_Casino.MenuFlags): F4SE's default without Custom Rendering and Assign Cursor To Renderer.}
Int Property ExtendedFlags = 2 AutoReadOnly Hidden
{F4SE extended flags: drop the cursor when a gamepad is in use.}
Int Property Stacks = 8 AutoReadOnly Hidden
{Stacks gathering at once: each native call costs its stack a frame, so their frames overlap.}
Int Property Most = 128 AutoReadOnly Hidden
{Recipes and ingredients one menu shows at most (a Papyrus array's size).}
FormList Property Tables Auto Const
{Every plugin's recipe table (F3NV_RecipeTable quests); a DLC's adds itself as it starts.}
String[] Property Texts Auto Const
{The menu's texts (FNV's settings), in F3NV_RecipeMenu.as's order.}
F3NV_Challenges Property Challenges Auto Const
{FNV's challenges quest, notified of craft-using-item challenges when a recipe is crafted; None without them.}

Keyword category
F3NV_RecipeTable[] pickTables
Int[] pickRecipes
Int picked
Form[] forms
String[] formNames
Int formCount
Int[] haves
Int[] flags
Int running
Int selected
Bool fresh

Event OnInit()
  Register()
EndEvent

Function Loaded()
  {A save was loaded: register the menu again (F4SE forgets it) and show the HUD.}
  Register()
  ShowHud(True)
EndFunction

Function Register()
  {Register the menu with F4SE and its events, each once (as F3NV_Casino.Register).}
  If !UI.IsMenuRegistered(MenuName)
    UI:MenuData data = new UI:MenuData
    data.menuFlags = MenuFlags
    data.extendedFlags = ExtendedFlags
    UI.RegisterCustomMenu(MenuName, MenuName, "root1", data)
  EndIf
  UnregisterForMenuOpenCloseEvent(MenuName)
  UnregisterForExternalEvent("F3NV_RecipeClose")
  UnregisterForExternalEvent("F3NV_RecipeCraft")
  UnregisterForExternalEvent("F3NV_RecipeLog")
  RegisterForMenuOpenCloseEvent(MenuName)
  RegisterForExternalEvent("F3NV_RecipeClose", "OnMenuClose")
  RegisterForExternalEvent("F3NV_RecipeCraft", "OnMenuCraft")
  RegisterForExternalEvent("F3NV_RecipeLog", "OnMenuLog")
EndFunction

Function ShowHud(Bool abShow)
  {Show or hide the game's HUD behind the menu, as F3NV_Casino.ShowHud.}
  If UI.IsMenuOpen("HUDMenu")
    CRUI_Framework.Set("HUDMenu", "root1.visible", abShow)
  EndIf
EndFunction

Function Show(Keyword akCategory)
  {FNV's ShowRecipeMenu: open category akCategory's recipes once no conversation is open (a dialogue line opens it as it ends).}
  If akCategory == None || UI.IsMenuOpen(MenuName)
    Return
  EndIf
  Var[] args = new Var[1]
  args[0] = akCategory
  CallFunctionNoWait("OpenWhenFree", args)
EndFunction

Function OpenWhenFree(Keyword akCategory)
  {Wait out an open conversation (30 seconds at most), then open the menu on akCategory.}
  Int waited = 0
  While UI.IsMenuOpen("DialogueMenu") && waited < 300
    Utility.Wait(0.1)
    waited += 1
  EndWhile
  category = akCategory
  selected = 0
  Register()
  UI.OpenMenu(MenuName)
EndFunction

Event OnMenuOpenCloseEvent(String asMenuName, Bool abOpening)
  If asMenuName != MenuName
    Return
  EndIf
  ShowHud(!abOpening)
  If abOpening
    fresh = True
    Collect()
    Gather()
  EndIf
EndEvent

Function Collect()
  {Every table's recipes in the category (Most at most), and the ingredients they name, each once.}
  pickTables = new F3NV_RecipeTable[128]
  pickRecipes = new Int[128]
  forms = new Form[128]
  formNames = new String[128]
  picked = 0
  formCount = 0
  Int size = Tables.GetSize()
  Int t = 0
  While t < size
    F3NV_RecipeTable table = Tables.GetAt(t) as F3NV_RecipeTable
    If table
      Keyword[] categories = table.Categories
      Int i = 0
      While i < categories.Length && picked < Most
        If categories[i] == category
          pickTables[picked] = table
          pickRecipes[picked] = i
          picked += 1
          AddInputs(table, i)
        EndIf
        i += 1
      EndWhile
    EndIf
    t += 1
  EndWhile
  Debug.Trace("F3NV_RecipeMenu: " + picked + " recipes, " + formCount + " ingredients in " + category)
EndFunction

Function AddInputs(F3NV_RecipeTable akTable, Int aiRecipe)
  {Recipe aiRecipe's ingredients into forms, each once.}
  Int[] ends = akTable.InputEnds
  Form[] inputs = akTable.InputForms
  String[] names = akTable.InputNames
  Int i = akTable.PartStart(ends, aiRecipe)
  While i < ends[aiRecipe]
    If forms.Find(inputs[i]) < 0 && formCount < Most
      forms[formCount] = inputs[i]
      formNames[formCount] = names[i]
      formCount += 1
    EndIf
    i += 1
  EndWhile
EndFunction

Function Gather()
  {Check every listed recipe and count every ingredient over Stacks stacks; the last to finish sends the menu.}
  haves = new Int[128]
  flags = new Int[128]
  running = Stacks
  Int s = 0
  While s < Stacks
    Var[] args = new Var[1]
    args[0] = s
    CallFunctionNoWait("Evaluate", args)
    s += 1
  EndWhile
EndFunction

Function Evaluate(Int aiFirst)
  {Every Stacks-th recipe from aiFirst: its flags (1 its conditions pass, 2 its skill is met); every Stacks-th ingredient: how many the player holds.}
  Actor player = Game.GetPlayer()
  Int i = aiFirst
  While i < picked
    flags[i] = (pickTables[i].Allowed(pickRecipes[i], player) as Int) + 2 * (pickTables[i].SkillMet(pickRecipes[i], player) as Int)
    i += Stacks
  EndWhile
  i = aiFirst
  While i < formCount
    haves[i] = player.GetItemCount(forms[i])
    i += Stacks
  EndWhile
  running -= 1
  If running == 0
    Send()
  EndIf
EndFunction

Function Send()
  {Hand the open menu the station, texts, the recipes (name, sub-category, skill text, flags, "ingredient:count" list), the ingredients' names and counts held, and whether the menu just opened; then reselect the recipe last made.}
  Var[] names = new Var[128]
  Var[] tabs = new Var[128]
  Var[] skills = new Var[128]
  Var[] marks = new Var[128]
  Var[] needs = new Var[128]
  Int i = 0
  While i < picked
    F3NV_RecipeTable table = pickTables[i]
    Int r = pickRecipes[i]
    names[i] = table.Names[r]
    tabs[i] = table.Tabs[r]
    skills[i] = table.SkillTexts[r]
    marks[i] = flags[i]
    needs[i] = Needs(table, r)
    i += 1
  EndWhile
  Var[] held = new Var[128]
  Var[] heldNames = new Var[128]
  i = 0
  While i < formCount
    held[i] = haves[i]
    heldNames[i] = formNames[i]
    i += 1
  EndWhile
  Var[] words = new Var[Texts.Length]
  i = 0
  While i < Texts.Length
    words[i] = Texts[i]
    i += 1
  EndWhile
  Var[] args = new Var[12]
  args[0] = Station()
  args[1] = Utility.VarArrayToVar(words)
  args[2] = picked
  args[3] = Utility.VarArrayToVar(names)
  args[4] = Utility.VarArrayToVar(tabs)
  args[5] = Utility.VarArrayToVar(skills)
  args[6] = Utility.VarArrayToVar(marks)
  args[7] = Utility.VarArrayToVar(needs)
  args[8] = formCount
  args[9] = Utility.VarArrayToVar(heldNames)
  args[10] = Utility.VarArrayToVar(held)
  args[11] = fresh
  fresh = False
  CRUI_Framework.Invoke(MenuName, "root1.Open", args)
  Var[] keep = new Var[1]
  keep[0] = selected
  CRUI_Framework.Invoke(MenuName, "root1.Select", keep)
EndFunction

String Function Station()
  {What the category's station is called: its first recipe's ("" with none).}
  If picked == 0
    Return ""
  EndIf
  Return pickTables[0].Stations[pickRecipes[0]]
EndFunction

String Function Needs(F3NV_RecipeTable akTable, Int aiRecipe)
  {Recipe aiRecipe's ingredients as "ingredient:count" joined by ",", each ingredient its place in forms.}
  Int[] ends = akTable.InputEnds
  Form[] inputs = akTable.InputForms
  Int[] counts = akTable.InputCounts
  String out = ""
  Int i = akTable.PartStart(ends, aiRecipe)
  While i < ends[aiRecipe]
    If out != ""
      out += ","
    EndIf
    out += (forms.Find(inputs[i]) as String) + ":" + (counts[i] as String)
    i += 1
  EndWhile
  Return out
EndFunction

Function OnMenuCraft(Int aiPick, Int aiTimes)
  {The player picked listed recipe aiPick, aiTimes over: make it, then send the menu its new counts.}
  If aiPick < 0 || aiPick >= picked
    Return
  EndIf
  selected = aiPick
  Int made = pickTables[aiPick].Craft(pickRecipes[aiPick], aiTimes, Game.GetPlayer(), Challenges)
  Debug.Trace("F3NV_RecipeMenu: made " + pickTables[aiPick].Names[pickRecipes[aiPick]] + " x" + made + " of " + aiTimes)
  Gather()
EndFunction

Function OnMenuClose()
  UI.CloseMenu(MenuName)
EndFunction

Function OnMenuLog(String asWhat)
  Debug.Trace("F3NV_RecipeMenu: " + asWhat)
EndFunction
