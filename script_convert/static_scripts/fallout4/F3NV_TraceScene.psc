ScriptName F3NV_TraceScene extends Scene Hidden
{Traces a dialogue scene beginning, ending, and each phase starting and completing (TES4Polyfill.TraceScene); phases past 48 are not traced; nothing while tracing is off. Keeps whether the scene plays and its quest, which TES4Polyfill.PlayingQuest reads without a call on the scene.
See: docs/fork/fo4_pipeline.md#dialogue-trace}

Quest Owner
Bool Playing = False

Function Fragment_Begin()
  Owner = GetOwningQuest()
  Playing = True
  TES4Polyfill.TraceScene(Self, "begin")
EndFunction

Function Fragment_End()
  Playing = False
  TES4Polyfill.TraceScene(Self, "end")
EndFunction

Quest Function OwnerWhilePlaying()
  {This scene's quest from its begin fragment to its end fragment, else None. Calls nothing native, so it still answers once the scene's script object is unbound as the scene ends.
  See: docs/commentary/script_convert.md#unbound-current-scene}
  If Playing
    Return Owner
  EndIf
  Return None
EndFunction

Function Fragment_Phase_01_Begin()
  TES4Polyfill.TraceScene(Self, "phase 1 start")
EndFunction

Function Fragment_Phase_01_End()
  TES4Polyfill.TraceScene(Self, "phase 1 done")
EndFunction

Function Fragment_Phase_02_Begin()
  TES4Polyfill.TraceScene(Self, "phase 2 start")
EndFunction

Function Fragment_Phase_02_End()
  TES4Polyfill.TraceScene(Self, "phase 2 done")
EndFunction

Function Fragment_Phase_03_Begin()
  TES4Polyfill.TraceScene(Self, "phase 3 start")
EndFunction

Function Fragment_Phase_03_End()
  TES4Polyfill.TraceScene(Self, "phase 3 done")
EndFunction

Function Fragment_Phase_04_Begin()
  TES4Polyfill.TraceScene(Self, "phase 4 start")
EndFunction

Function Fragment_Phase_04_End()
  TES4Polyfill.TraceScene(Self, "phase 4 done")
EndFunction

Function Fragment_Phase_05_Begin()
  TES4Polyfill.TraceScene(Self, "phase 5 start")
EndFunction

Function Fragment_Phase_05_End()
  TES4Polyfill.TraceScene(Self, "phase 5 done")
EndFunction

Function Fragment_Phase_06_Begin()
  TES4Polyfill.TraceScene(Self, "phase 6 start")
EndFunction

Function Fragment_Phase_06_End()
  TES4Polyfill.TraceScene(Self, "phase 6 done")
EndFunction

Function Fragment_Phase_07_Begin()
  TES4Polyfill.TraceScene(Self, "phase 7 start")
EndFunction

Function Fragment_Phase_07_End()
  TES4Polyfill.TraceScene(Self, "phase 7 done")
EndFunction

Function Fragment_Phase_08_Begin()
  TES4Polyfill.TraceScene(Self, "phase 8 start")
EndFunction

Function Fragment_Phase_08_End()
  TES4Polyfill.TraceScene(Self, "phase 8 done")
EndFunction

Function Fragment_Phase_09_Begin()
  TES4Polyfill.TraceScene(Self, "phase 9 start")
EndFunction

Function Fragment_Phase_09_End()
  TES4Polyfill.TraceScene(Self, "phase 9 done")
EndFunction

Function Fragment_Phase_10_Begin()
  TES4Polyfill.TraceScene(Self, "phase 10 start")
EndFunction

Function Fragment_Phase_10_End()
  TES4Polyfill.TraceScene(Self, "phase 10 done")
EndFunction

Function Fragment_Phase_11_Begin()
  TES4Polyfill.TraceScene(Self, "phase 11 start")
EndFunction

Function Fragment_Phase_11_End()
  TES4Polyfill.TraceScene(Self, "phase 11 done")
EndFunction

Function Fragment_Phase_12_Begin()
  TES4Polyfill.TraceScene(Self, "phase 12 start")
EndFunction

Function Fragment_Phase_12_End()
  TES4Polyfill.TraceScene(Self, "phase 12 done")
EndFunction

Function Fragment_Phase_13_Begin()
  TES4Polyfill.TraceScene(Self, "phase 13 start")
EndFunction

Function Fragment_Phase_13_End()
  TES4Polyfill.TraceScene(Self, "phase 13 done")
EndFunction

Function Fragment_Phase_14_Begin()
  TES4Polyfill.TraceScene(Self, "phase 14 start")
EndFunction

Function Fragment_Phase_14_End()
  TES4Polyfill.TraceScene(Self, "phase 14 done")
EndFunction

Function Fragment_Phase_15_Begin()
  TES4Polyfill.TraceScene(Self, "phase 15 start")
EndFunction

Function Fragment_Phase_15_End()
  TES4Polyfill.TraceScene(Self, "phase 15 done")
EndFunction

Function Fragment_Phase_16_Begin()
  TES4Polyfill.TraceScene(Self, "phase 16 start")
EndFunction

Function Fragment_Phase_16_End()
  TES4Polyfill.TraceScene(Self, "phase 16 done")
EndFunction

Function Fragment_Phase_17_Begin()
  TES4Polyfill.TraceScene(Self, "phase 17 start")
EndFunction

Function Fragment_Phase_17_End()
  TES4Polyfill.TraceScene(Self, "phase 17 done")
EndFunction

Function Fragment_Phase_18_Begin()
  TES4Polyfill.TraceScene(Self, "phase 18 start")
EndFunction

Function Fragment_Phase_18_End()
  TES4Polyfill.TraceScene(Self, "phase 18 done")
EndFunction

Function Fragment_Phase_19_Begin()
  TES4Polyfill.TraceScene(Self, "phase 19 start")
EndFunction

Function Fragment_Phase_19_End()
  TES4Polyfill.TraceScene(Self, "phase 19 done")
EndFunction

Function Fragment_Phase_20_Begin()
  TES4Polyfill.TraceScene(Self, "phase 20 start")
EndFunction

Function Fragment_Phase_20_End()
  TES4Polyfill.TraceScene(Self, "phase 20 done")
EndFunction

Function Fragment_Phase_21_Begin()
  TES4Polyfill.TraceScene(Self, "phase 21 start")
EndFunction

Function Fragment_Phase_21_End()
  TES4Polyfill.TraceScene(Self, "phase 21 done")
EndFunction

Function Fragment_Phase_22_Begin()
  TES4Polyfill.TraceScene(Self, "phase 22 start")
EndFunction

Function Fragment_Phase_22_End()
  TES4Polyfill.TraceScene(Self, "phase 22 done")
EndFunction

Function Fragment_Phase_23_Begin()
  TES4Polyfill.TraceScene(Self, "phase 23 start")
EndFunction

Function Fragment_Phase_23_End()
  TES4Polyfill.TraceScene(Self, "phase 23 done")
EndFunction

Function Fragment_Phase_24_Begin()
  TES4Polyfill.TraceScene(Self, "phase 24 start")
EndFunction

Function Fragment_Phase_24_End()
  TES4Polyfill.TraceScene(Self, "phase 24 done")
EndFunction

Function Fragment_Phase_25_Begin()
  TES4Polyfill.TraceScene(Self, "phase 25 start")
EndFunction

Function Fragment_Phase_25_End()
  TES4Polyfill.TraceScene(Self, "phase 25 done")
EndFunction

Function Fragment_Phase_26_Begin()
  TES4Polyfill.TraceScene(Self, "phase 26 start")
EndFunction

Function Fragment_Phase_26_End()
  TES4Polyfill.TraceScene(Self, "phase 26 done")
EndFunction

Function Fragment_Phase_27_Begin()
  TES4Polyfill.TraceScene(Self, "phase 27 start")
EndFunction

Function Fragment_Phase_27_End()
  TES4Polyfill.TraceScene(Self, "phase 27 done")
EndFunction

Function Fragment_Phase_28_Begin()
  TES4Polyfill.TraceScene(Self, "phase 28 start")
EndFunction

Function Fragment_Phase_28_End()
  TES4Polyfill.TraceScene(Self, "phase 28 done")
EndFunction

Function Fragment_Phase_29_Begin()
  TES4Polyfill.TraceScene(Self, "phase 29 start")
EndFunction

Function Fragment_Phase_29_End()
  TES4Polyfill.TraceScene(Self, "phase 29 done")
EndFunction

Function Fragment_Phase_30_Begin()
  TES4Polyfill.TraceScene(Self, "phase 30 start")
EndFunction

Function Fragment_Phase_30_End()
  TES4Polyfill.TraceScene(Self, "phase 30 done")
EndFunction

Function Fragment_Phase_31_Begin()
  TES4Polyfill.TraceScene(Self, "phase 31 start")
EndFunction

Function Fragment_Phase_31_End()
  TES4Polyfill.TraceScene(Self, "phase 31 done")
EndFunction

Function Fragment_Phase_32_Begin()
  TES4Polyfill.TraceScene(Self, "phase 32 start")
EndFunction

Function Fragment_Phase_32_End()
  TES4Polyfill.TraceScene(Self, "phase 32 done")
EndFunction

Function Fragment_Phase_33_Begin()
  TES4Polyfill.TraceScene(Self, "phase 33 start")
EndFunction

Function Fragment_Phase_33_End()
  TES4Polyfill.TraceScene(Self, "phase 33 done")
EndFunction

Function Fragment_Phase_34_Begin()
  TES4Polyfill.TraceScene(Self, "phase 34 start")
EndFunction

Function Fragment_Phase_34_End()
  TES4Polyfill.TraceScene(Self, "phase 34 done")
EndFunction

Function Fragment_Phase_35_Begin()
  TES4Polyfill.TraceScene(Self, "phase 35 start")
EndFunction

Function Fragment_Phase_35_End()
  TES4Polyfill.TraceScene(Self, "phase 35 done")
EndFunction

Function Fragment_Phase_36_Begin()
  TES4Polyfill.TraceScene(Self, "phase 36 start")
EndFunction

Function Fragment_Phase_36_End()
  TES4Polyfill.TraceScene(Self, "phase 36 done")
EndFunction

Function Fragment_Phase_37_Begin()
  TES4Polyfill.TraceScene(Self, "phase 37 start")
EndFunction

Function Fragment_Phase_37_End()
  TES4Polyfill.TraceScene(Self, "phase 37 done")
EndFunction

Function Fragment_Phase_38_Begin()
  TES4Polyfill.TraceScene(Self, "phase 38 start")
EndFunction

Function Fragment_Phase_38_End()
  TES4Polyfill.TraceScene(Self, "phase 38 done")
EndFunction

Function Fragment_Phase_39_Begin()
  TES4Polyfill.TraceScene(Self, "phase 39 start")
EndFunction

Function Fragment_Phase_39_End()
  TES4Polyfill.TraceScene(Self, "phase 39 done")
EndFunction

Function Fragment_Phase_40_Begin()
  TES4Polyfill.TraceScene(Self, "phase 40 start")
EndFunction

Function Fragment_Phase_40_End()
  TES4Polyfill.TraceScene(Self, "phase 40 done")
EndFunction

Function Fragment_Phase_41_Begin()
  TES4Polyfill.TraceScene(Self, "phase 41 start")
EndFunction

Function Fragment_Phase_41_End()
  TES4Polyfill.TraceScene(Self, "phase 41 done")
EndFunction

Function Fragment_Phase_42_Begin()
  TES4Polyfill.TraceScene(Self, "phase 42 start")
EndFunction

Function Fragment_Phase_42_End()
  TES4Polyfill.TraceScene(Self, "phase 42 done")
EndFunction

Function Fragment_Phase_43_Begin()
  TES4Polyfill.TraceScene(Self, "phase 43 start")
EndFunction

Function Fragment_Phase_43_End()
  TES4Polyfill.TraceScene(Self, "phase 43 done")
EndFunction

Function Fragment_Phase_44_Begin()
  TES4Polyfill.TraceScene(Self, "phase 44 start")
EndFunction

Function Fragment_Phase_44_End()
  TES4Polyfill.TraceScene(Self, "phase 44 done")
EndFunction

Function Fragment_Phase_45_Begin()
  TES4Polyfill.TraceScene(Self, "phase 45 start")
EndFunction

Function Fragment_Phase_45_End()
  TES4Polyfill.TraceScene(Self, "phase 45 done")
EndFunction

Function Fragment_Phase_46_Begin()
  TES4Polyfill.TraceScene(Self, "phase 46 start")
EndFunction

Function Fragment_Phase_46_End()
  TES4Polyfill.TraceScene(Self, "phase 46 done")
EndFunction

Function Fragment_Phase_47_Begin()
  TES4Polyfill.TraceScene(Self, "phase 47 start")
EndFunction

Function Fragment_Phase_47_End()
  TES4Polyfill.TraceScene(Self, "phase 47 done")
EndFunction

Function Fragment_Phase_48_Begin()
  TES4Polyfill.TraceScene(Self, "phase 48 start")
EndFunction

Function Fragment_Phase_48_End()
  TES4Polyfill.TraceScene(Self, "phase 48 done")
EndFunction
