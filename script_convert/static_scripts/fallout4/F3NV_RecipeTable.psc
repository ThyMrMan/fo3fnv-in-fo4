ScriptName F3NV_RecipeTable extends Quest Const
{One plugin's FNV recipes for the recipe menu (F3NV_RecipeMenu), written by the build: per recipe its name, station, sub-category, category keyword and skill; then every recipe's ingredients, outputs and condition rows in turn, recipe i's ending before its *Ends[i]. It joins the menu's list as it starts. See docs/fork/fo4_crafting_plan.md#built}

FormList Property Tables Auto Const
{The menu's list of tables.}
String[] Property Names Auto Const
String[] Property Stations Auto Const
{Per recipe: what its station is called (FNV's "Made at").}
String[] Property Tabs Auto Const
{Per recipe: its sub-category's name ("" for none).}
Keyword[] Property Categories Auto Const
{Per recipe: its category's keyword, as ShowRecipeMenu names it.}
ActorValue[] Property Skills Auto Const
{Per recipe: the skill it needs (None for none), at SkillLevels; SkillTexts says it as FNV does.}
String[] Property SkillTexts Auto Const
Int[] Property SkillLevels Auto Const
Int[] Property InputEnds Auto Const
Form[] Property InputForms Auto Const
Int[] Property InputCounts Auto Const
String[] Property InputNames Auto Const
Int[] Property OutputEnds Auto Const
Form[] Property OutputForms Auto Const
Int[] Property OutputCounts Auto Const
Int[] Property RowEnds Auto Const
Int[] Property RowCodes Auto Const
{Per condition row: what Test checks (the build's recipe_rows.CODES).}
Form[] Property RowForms Auto Const
Int[] Property RowParams Auto Const
ObjectReference[] Property RowSubjects Auto Const
{Per row: the reference it runs on; None for the player.}
Int[] Property RowOps Auto Const
{Per row: the comparison (0 ==, 1 !=, 2 >, 3 >=, 4 <, 5 <=), plus 8 when it ORs with the next row.}
Float[] Property RowValues Auto Const
String[] Property RowScripts Auto Const
String[] Property RowProperties Auto Const

Event OnInit()
  If Tables && Tables.Find(Self) < 0
    Tables.AddForm(Self)
  EndIf
EndEvent

Int Function PartStart(Int[] aiEnds, Int aiRecipe)
  {Where recipe aiRecipe's part starts in a joined list whose ends are aiEnds.}
  If aiRecipe == 0
    Return 0
  EndIf
  Return aiEnds[aiRecipe - 1]
EndFunction

Bool Function SkillMet(Int aiRecipe, Actor akPlayer)
  {Whether akPlayer has the skill recipe aiRecipe needs (its value now, buffs included, as FNV checks).}
  ActorValue skill = Skills[aiRecipe]
  Return !skill || akPlayer.GetValue(skill) >= SkillLevels[aiRecipe]
EndFunction

Bool Function Allowed(Int aiRecipe, Actor akPlayer)
  {Whether recipe aiRecipe's conditions pass: rows ORed with the next form a group true when any is, and every group must be true (FO4's and FNV's rule).}
  Int i = PartStart(RowEnds, aiRecipe)
  Int last = RowEnds[aiRecipe]
  Bool all = True
  Bool anyMet = False
  Bool inGroup = False
  While i < last && all
    Bool met = Compare(Test(i, akPlayer), RowOps[i] % 8, RowValues[i])
    If RowOps[i] >= 8
      anyMet = anyMet || met
      inGroup = True
    Else
      all = met || (inGroup && anyMet)
      anyMet = False
      inGroup = False
    EndIf
    i += 1
  EndWhile
  Return all && (!inGroup || anyMet)
EndFunction

Bool Function Compare(Float afHave, Int aiOp, Float afValue) Global
  {afHave against afValue by comparison aiOp (0 ==, 1 !=, 2 >, 3 >=, 4 <, 5 <=).}
  If aiOp == 0
    Return afHave == afValue
  ElseIf aiOp == 1
    Return afHave != afValue
  ElseIf aiOp == 2
    Return afHave > afValue
  ElseIf aiOp == 3
    Return afHave >= afValue
  ElseIf aiOp == 4
    Return afHave < afValue
  EndIf
  Return afHave <= afValue
EndFunction

Float Function Test(Int aiRow, Actor akPlayer)
  {Row aiRow's value now: its condition function's Papyrus call, on its reference or akPlayer.}
  ObjectReference subject = RowSubjects[aiRow]
  If !subject
    subject = akPlayer
  EndIf
  Form f = RowForms[aiRow]
  Int code = RowCodes[aiRow]
  If code == 1
    Return subject.GetValue(f as ActorValue)
  ElseIf code == 2
    Return (subject as Actor).HasPerk(f as Perk) as Int
  ElseIf code == 3
    Return (subject as Actor).HasMagicEffect(f as MagicEffect) as Int
  ElseIf code == 4
    Return subject.GetItemCount(f)
  ElseIf code == 5
    Return (subject as Actor).IsEquipped(f) as Int
  ElseIf code == 6
    Return (subject.GetParentCell() == f as Cell) as Int
  ElseIf code == 7
    Location here = subject.GetCurrentLocation()
    Return (here && here.HasKeyword(f as Keyword)) as Int
  ElseIf code == 10
    Return (f as ActorBase).GetDeadCount()
  ElseIf code == 11
    Return (f.CastAs(RowScripts[aiRow]).GetPropertyValue(RowProperties[aiRow])) as Float
  ElseIf code == 12
    Return (f as GlobalVariable).GetValue()
  ElseIf code == 13
    Return subject.IsMapMarkerVisible() as Int
  EndIf
  Return QuestTest(code, f as Quest, RowParams[aiRow])
EndFunction

Float Function QuestTest(Int aiCode, Quest akQuest, Int aiParam) Global
  {A quest row's value: its stage (8), stage aiParam done (9), completed (14), running (15).}
  If aiCode == 8
    Return akQuest.GetStage()
  ElseIf aiCode == 9
    Return akQuest.IsStageDone(aiParam) as Int
  ElseIf aiCode == 14
    Return akQuest.IsCompleted() as Int
  EndIf
  Return akQuest.IsRunning() as Int
EndFunction

Int Function Craft(Int aiRecipe, Int aiTimes, Actor akPlayer, F3NV_Challenges akChallenges = None)
  {Make recipe aiRecipe up to aiTimes over for akPlayer, as FNV's CraftRecipe: take its ingredients, give every output, notify craft challenges; how many were made (fewer when the ingredients run short).}
  Int first = PartStart(InputEnds, aiRecipe)
  Int last = InputEnds[aiRecipe]
  Int times = aiTimes
  Int i = first
  While i < last
    If InputCounts[i] > 0 && akPlayer.GetItemCount(InputForms[i]) / InputCounts[i] < times
      times = akPlayer.GetItemCount(InputForms[i]) / InputCounts[i]
    EndIf
    i += 1
  EndWhile
  If times <= 0
    Return 0
  EndIf
  i = first
  While i < last
    akPlayer.RemoveItem(InputForms[i], InputCounts[i] * times, True)
    If akChallenges
      akChallenges.Note(akChallenges.CraftEvent, -1, times, None, InputForms[i])
    EndIf
    i += 1
  EndWhile
  i = PartStart(OutputEnds, aiRecipe)
  While i < OutputEnds[aiRecipe]
    akPlayer.AddItem(OutputForms[i], OutputCounts[i] * times, True)
    i += 1
  EndWhile
  If akChallenges
    akChallenges.CountGame("Items Crafted", times)
  EndIf
  Return times
EndFunction
