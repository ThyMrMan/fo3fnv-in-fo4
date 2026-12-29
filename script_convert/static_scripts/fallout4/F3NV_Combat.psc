ScriptName F3NV_Combat Native Hidden
{FO3/FNV combat rules in the F3NV F4SE plugin: a child a script sent into a fight keeps fighting (version 4 and up), as FO3/FNV never make a child flee (docs/fork/fo4_pipeline.md#child-flee); NPCs flee by FO3/FNV's rule (version 6 and up, docs/fork/fo4_combat_feel.md#flee-rule); V.A.T.S. caps and cloaks by FO3/FNV's rule (version 7 and up, docs/reference/fallout_vats.md#vats-ours).}

Function KeepFighting(Actor akActor, Bool abOn) Global Native
{Mark (abOn) or unmark akActor; a marked child fights instead of fleeing. The mark lasts this session only.}

Function SetFleeRules(Float afBoostRadius) Global Native
{Flee by FO3/FNV's rule: while the strength ratio is under the confidence tier's threshold minus the fight's modifier; a fleeing actor steps one tier up when hit, or when its target is within afBoostRadius (fCombatFleeBoostConfidenceTargetRadius) at a threat update. Until called, FO4's rule applies. Lasts this session only.}

Function ForceFlee(Actor akActor, Cell akCell, ObjectReference akTo) Global Native
{FO3/FNV's ForceFlee: unless it is fighting, akActor runs from the threats around it, to akTo or into akCell when given.}

Function SetVatsRules(Float afMaxChance, Float afStealthMult, ActorValue akCloak, ActorValue akSeesCloaked) Global Native
{V.A.T.S. by FO3/FNV's rule: a part's hit chance times afStealthMult (fVATSStealthMult) while the target's akCloak is above 0 and the player's akSeesCloaked is not, then capped at afMaxChance (fVATSMaxChance / 100), before Mod VATS Hit Chance perks. Until called, FO4's chance applies. Lasts this session only.}

Function SetVATSTarget(ObjectReference akRef, Bool abOn) Global Native
{Toggle akRef's per-reference V.A.T.S.-targetable override (0x312F10, as FO3/FNV's SetVatsTarget) so destructible traps and objects enter V.A.T.S. when abOn is True.}

Bool Function HiddenFromPlayer(ObjectReference akActor) Global Native
{ShowOff IsActorInvisibleToPlayer: akActor is cloaked and the player does not see cloaked people. False until SetVatsRules.}

Function SetWeightRule(Form akKey, Float afMinWeight, Float afMaxWeight, Float afMult, Bool abWeaponsOnly) Global Native
{Register or update an inventory item weight multiplier for the player keyed by akKey (Pack Rat: max 2.0 x0.5; Heavyweight: weapons min 10.0 x0.5), refreshing carry weight immediately.}

Function ClearWeightRule(Form akKey) Global Native
{Remove the player inventory item weight rule keyed by akKey and refresh carry weight.}
