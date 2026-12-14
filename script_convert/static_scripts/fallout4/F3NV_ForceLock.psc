ScriptName F3NV_ForceLock extends Perk Hidden
{FO3/FNV's Force Lock, a choice on a lock the player may pick (the skill gates perk's Activate entry). See: docs/reference/fallout_lock_hack_pickpocket.md#force-lock}

ActorValue Property Lockpick Auto Const
Float Property SkillBase Auto Const
{fLockSkillBase: the chance at the lock's own requirement.}
Float[] Property XP Auto Const
{iXPRewardPickLock* by lock level, Very Easy to Very Hard.}
String Property BrokenText Auto Const
{The source game's sLockBroken.}
F3NV_FalloutStandings Property Standings Auto Const

Function Fragment_Entry_00(ObjectReference akTargetRef, Actor akActor)
  {Force akTargetRef's lock: the chance is Lockpick past its level (0, 25, 50, 75 or 100, rounded up) plus SkillBase, in percent. Forced, it opens as a picked one does, with its XP, count and crime; else it is broken.}
  Int level = akTargetRef.GetLockLevel()
  If !akTargetRef.IsLocked() || level > 100
    Return
  EndIf
  Int step = Math.Ceiling(level / 25.0)
  If Utility.RandomInt(0, 99) >= akActor.GetValue(Lockpick) - step * 25 + SkillBase
    F3NV_Locks.Break(akTargetRef)
    Debug.Notification(BrokenText)
    Return
  EndIf
  F3NV_Locks.Caught(akTargetRef)
  Standings.ChargeWronged()
  akTargetRef.Unlock()
  Game.RewardPlayerXP(XP[step] as Int)
  Game.IncrementStat("Locks Picked")
  akTargetRef.Activate(akActor)
EndFunction
