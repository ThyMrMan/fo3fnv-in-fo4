ScriptName F3NV_Arrays Native Hidden
{An xNVSE array (CRUI_Array's Var[]) held inside another one, by reference as in xNVSE: F4SE's VarToVarArray and VarArrayToVar copy, so a write into an inner array was lost. Natives of F3NV.dll (arrays.cpp). See docs/fork/nvse_script_language.md#nested-arrays}

Var[] Function ArrayOf(Var akHolder) Global Native
{The array akHolder holds, not a copy; None when it holds none.}

Var Function VarOf(Var[] akArray) Global Native
{A Var holding akArray itself; None for the null array.}

Var[] Function DeepCopy(Var[] akArray) Global
  {xNVSE ar_DeepCopy: a new array whose inner arrays are new too.}
  Var[] made = CRUI_Array.Copy(akArray)
  Int i = 1
  While made && i < made.Length
    Var[] inner = ArrayOf(made[i])
    If inner
      made[i] = VarOf(DeepCopy(inner))
    EndIf
    i += 1
  EndWhile
  Return made
EndFunction
