ScriptName F3NV_Factions Native Hidden
{Faction questions the F3NV F4SE plugin answers in one call (version 20 and up). See docs/fork/fo4_pipeline.md#crime-factions-at-once}

Form[] Function Among(Actor akActor, FormList akFactions) Global Native
{The factions of akFactions that akActor is in, as Actor.IsInFaction reads each, in the list's order.}
