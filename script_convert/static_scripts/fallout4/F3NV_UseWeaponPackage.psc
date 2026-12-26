ScriptName F3NV_UseWeaponPackage extends Package Hidden
{The end of a Use Weapon package made from an FNV script UseWeapon call (TES4Polyfill.UseWeapon): once its shots are fired the package completes, and FNV's actor goes back to its own packages, so the actor leaves the script package and its target link. See docs/fork/fo4_pipeline.md#script-use-weapon}

F3NV_ScriptPackages Property Packages Auto Const
{The build's script-package quest, which runs the package through an alias.}
Keyword Property TargetLink Auto Const
{FalloutHelpers.esl's F3NV_UseWeaponTarget, the link the package shoots along.}

Weapon Property Gun Auto Const
{A creature's built-in weapon, which its Fallout 4 stand-in does not carry: TES4Polyfill.UseWeapon gives it to the actor before the package runs. None for a weapon the actor carries itself.}

; Fragment_0: OnEnd.
Function Fragment_0(Actor akActor)
  If Packages
    Packages.Remove(akActor)
  EndIf
  akActor.SetLinkedRef(None, TargetLink)
EndFunction
