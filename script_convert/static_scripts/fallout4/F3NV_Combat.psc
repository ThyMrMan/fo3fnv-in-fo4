ScriptName F3NV_Combat Native Hidden
{FO3/FNV combat rules in the F3NV F4SE plugin: a child a script sent into a fight keeps fighting (version 4 and up), as FO3/FNV never make a child flee (docs/fork/fo4_pipeline.md#child-flee); NPCs flee by FO3/FNV's rule (version 6 and up, docs/fork/fo4_combat_feel.md#flee-rule).}

Function KeepFighting(Actor akActor, Bool abOn) Global Native
{Mark (abOn) or unmark akActor; a marked child fights instead of fleeing. The mark lasts this session only.}

Function SetFleeRules(Float afBoostRadius) Global Native
{Flee by FO3/FNV's rule: while the strength ratio is under the confidence tier's threshold minus the fight's modifier; a fleeing actor steps one tier up when hit, or when its target is within afBoostRadius (fCombatFleeBoostConfidenceTargetRadius) at a threat update. Until called, FO4's rule applies. Lasts this session only.}
