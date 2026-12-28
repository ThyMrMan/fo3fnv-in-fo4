ScriptName F3NV_FormListAdds extends Quest Const
{A plugin's additions to its masters' form lists and perks, made at run time on a start-game quest of that plugin: Forms[i] goes into Lists[i] (FormList.AddForm, kept by the save), and the player gets Perks (the plugin's own, holding the entries it adds to a master perk, each gated on that perk). Additions stack, so any number of plugins can add to one list or perk in any load order, none overriding it; one plugin adds at a time (F3NV_State.AddForms), so lists paired by position stay paired. See docs/fork/fo4_plugin_layout.md#dlc-lists}

FormList[] Property Lists Auto Const
Form[] Property Forms Auto Const
{Parallel to Lists: the form added to each.}
Perk[] Property Perks Auto Const

Event OnQuestInit()
  TES4Polyfill.SourceState().AddForms(Lists, Forms)
  Actor player = Game.GetPlayer()
  Int i = 0
  While i < Perks.Length
    If Perks[i] && !player.HasPerk(Perks[i])
      player.AddPerk(Perks[i])
    EndIf
    i += 1
  EndWhile
EndEvent
