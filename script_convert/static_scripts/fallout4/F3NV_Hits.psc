ScriptName F3NV_Hits Native Hidden
{The hits the F3NV F4SE plugin saw (Fallout 4's hit and limb-cripple events), added up by kind, victim, weapon and limb. See docs/fork/fo4_pipeline.md#hit-events}

Struct Hit
  Int kind
  {The player's (queue 0): 6 damage, 7 hit, 8 critical, 9 knockdown, 10 crippled limb, as F3NV_Challenges' events; 14 a V.A.T.S. hit. Followers' (queue 1): 11 a hit stopped by the target's armor, 12 knocked down, 13 a limb crippled.}
  ObjectReference victim
  {The actor hit (queue 1: the follower it is about).}
  Form weaponUsed
  ActorValue limb
  {The condition of the limb hit or crippled; None for none.}
  Int amount
EndStruct

Hit[] Function Take(Int aiQueue) Global Native
{What came for aiQueue (0 the player's hits, 1 the followers') since the last call.}
