ScriptName F3NV_Damage Native Hidden
{FO3/FNV Damage Threshold and Damage Resistance: the F3NV F4SE plugin replaces FO4's resistance curve for physical and energy damage with FNV's (damage x (1 - DR), minus DT, at least the floor).}

Function SetRules(Float afMinDamage, Float afMaxResist, ActorValue akResist, ActorValue akThreshold, ActorValue akEnergy) Global Native
{FNV's floor (fMinDamMultiplier) and DR cap (fMaxArmorRating / 100); the actor values of FNV's DR, FNV's DT (FO4's DamageResist) and FO4's EnergyResist. Until called, FO4's curve applies.}

Function SetBonuses(Keyword[] akWeapons, ActorValue[] akThresholds) Global Native
{A target's bonus DT against one weapon skill (Stonewall, Hit the Deck): each skill's weapon keyword and, at the same index, the actor value holding the bonus.}

Function SetArmorStep(Float afBlockBase, Float afBlockMult, ActorValue akMeleeSkill, ActorValue akUnarmedSkill, Keyword[] akWeaponAnims) Global Native
{FNV's armor step: DT is multiplied by the attacker's Mod Ricochet Damage entries (FNV's damage perks and rounds, which FNV applies after DT), and a block adds afBlockBase + afBlockMult x the blocker's base Melee Weapons or Unarmed; akWeaponAnims are FNV's weapon animation type keywords in FNV's order. Fallout 3 never calls it.}
