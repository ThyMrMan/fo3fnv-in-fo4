ScriptName F3NV_Locks Native Hidden
{FO3/FNV's lockpicking, hacking and pickpocketing in the F3NV F4SE plugin (version 16 and up). See docs/reference/fallout_lock_hack_pickpocket.md#ours}

Function SetRules(ActorValue akLockpick, ActorValue akScience, ActorValue akSneak, Float afPinBonus, Bool abHackKarma, Float[] afPickXP, Float[] afHackXP) Global Native
{Run the three by the source game's rules for converted locks, terminals and people: the sweet spot by the lock's level, the pin's seconds 1 + afPinBonus per point of akLockpick, the words by akScience past the terminal's requirement and its level, lockouts for good, the pickpocket chance by both sides' akSneak, the XP by level (Very Easy to Very Hard). abHackKarma: starting to hack an owned terminal wrongs its owner (F3NV_Theft.Wronged). Until called, FO4's rules apply. Lasts this session only.}

Bool Function Caught(ObjectReference akLock) Global Native
{The crime of forcing akLock, as Fallout 4's lock menu finds it: whether its owner's people saw, which raises the alarm; unseen, the owner is wronged (F3NV_Theft.Wronged).}

Function Break(ObjectReference akLock) Global Native
{Break akLock: Fallout 4's own broken lock, which no one can pick; once broken, the player can still pick it while Infiltrator holds.}
