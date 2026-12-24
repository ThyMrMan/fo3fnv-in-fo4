ScriptName F3NV_CompanionWheelTable extends Quest Const
{One plugin's part of FNV's companion wheel (F3NV_CompanionWheel), written by the build: the Custom topics its follower quests say for the wheel's buttons, and the converted scripts its companions carry with the follower variables each declares. It joins the wheel's list as it starts. See docs/fork/fo4_pipeline.md#companion-wheel}

FormList Property Tables Auto Const
{The wheel's list of tables.}
Int[] Property Slots Auto Const
{Per topic: what it says (F3NV_CompanionWheel's Say* slots).}
Int[] Property TopicIds Auto Const
{Per topic: its id in TopicFiles' plugin, looked up when said (a topic of a stopped quest binds to None).}
String[] Property TopicFiles Auto Const
String[] Property Scripts Auto Const
{Per companion script: its name, for CastAs.}
Int[] Property Declared Auto Const
{Per companion script: the follower variables it declares (F3NV_CompanionWheel's Has* bits).}

Event OnInit()
  If Tables && Tables.Find(Self) < 0
    Tables.AddForm(Self)
  EndIf
EndEvent
