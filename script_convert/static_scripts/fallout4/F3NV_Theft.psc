ScriptName F3NV_Theft Native Hidden
{Whom the player wronged, noted by the F3NV F4SE plugin: the owner of a world item picked up (version 5 and up), before the game took it, as FO3/FNV's steal alarm reads it; of a lock picked unseen or, in FO3, a terminal hacked; and each person pickpocketed (version 16 and up). See docs/fork/fo4_pipeline.md#steal-karma}

Form Function PickedUpOwner(Form akBase) Global Native
{The owner (the item's own, else its cell's) of the world item of akBase the player last picked up, once; None when it had none or none was picked up.}

Form Function Wronged() Global Native
{One whom the player wronged since the last call, once: the owner (an NPC's base or a faction) of a lock or terminal, or the Actor pickpocketed. None when there is no more.}
