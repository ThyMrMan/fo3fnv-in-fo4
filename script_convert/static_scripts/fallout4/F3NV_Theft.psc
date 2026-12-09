ScriptName F3NV_Theft Native Hidden
{The owner of a world item the player picked up, noted by the F3NV F4SE plugin (version 5 and up) before the game took it, as FO3/FNV's steal alarm reads it. See docs/fork/fo4_pipeline.md#steal-karma}

Form Function PickedUpOwner(Form akBase) Global Native
{The owner (the item's own, else its cell's) of the world item of akBase the player last picked up, once; None when it had none or none was picked up.}
