ScriptName F3NV_Busy Native Hidden
{What a converted poll asks before its body, answered by the F3NV F4SE plugin (version 21 and up) without waiting for the next frame. Scripts ask TES4Polyfill.Busy, InMenuMode, PlayerTalks and SafeGameModeGate, which use these. See docs/reference/fallout_script_timing.md#busy}

Int Function Now() Global Native
{Below 4 the answer is whole: 1 for an open menu (TES4Polyfill.InMenuMode) plus 2 while the player talks. From 4 up only the scripts know whether the player talks: odd still means an open menu, and the number is for Quiet.}

Function Talk(ObjectReference akSpeaker) Global Native
{A line in the player's dialogue began, said by akSpeaker (F3NV_State.Talked, which keeps the speaker first).}

Function Quiet(Int aiNow) Global Native
{No speaker is kept on F3NV_State, read after Now answered aiNow: nobody talks until the next Talk. Nothing if a line began since.}

Bool Function Live(ObjectReference akRef) Global Native
{Whether akRef is placed in the world, in an attached cell or with its 3D loaded (TES4Polyfill.SafeGameModeGate).}
