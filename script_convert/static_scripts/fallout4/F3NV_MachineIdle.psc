ScriptName F3NV_MachineIdle extends TopicInfo Hidden
{On an FNV line whose speaker, a talking machine, plays idles as it is said: each plays on the machine's look Starts[i] seconds into the line, when its response begins. See docs/fork/fo4_creature_audit.md#talking-machine-idles}

String[] Property Clips Auto Const
Float[] Property Seconds Auto Const
Float[] Property Starts Auto Const

Event OnBegin(ObjectReference akSpeakerRef, bool abHasBeenSaid)
  Float passed = 0.0
  Int i = 0
  While i < Clips.Length
    If Starts[i] > passed
      Utility.Wait(Starts[i] - passed)
      passed = Starts[i]
      If !(akSpeakerRef as Actor).IsTalking()
        Return
      EndIf
    EndIf
    TES4Polyfill.MachineIdle(akSpeakerRef, Clips[i], Seconds[i])
    i += 1
  EndWhile
EndEvent
