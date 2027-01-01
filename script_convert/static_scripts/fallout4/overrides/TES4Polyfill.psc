; Fallout 4 overrides for TES4Polyfill.psc: only the functions whose Fallout 4 body differs.
; Each sits under "; fallout4: replaces <Name> <sha1 of the shared block>" or "; fallout4: new".
; AV(), the actor value lookup, is generated from constants.FALLOUT4_ACTOR_VALUE_IDS.
; See docs/fork/fo4_spikes.md#spike-3-helpers

; fallout4: replaces HasVampireFed af5b2d65dc74ba2be98c146ce8c122f63b07248a
Bool Function HasVampireFed() Global
  {Oblivion vampirism: FO3/FNV have none.}
  Return False
EndFunction

; fallout4: replaces IsTES4Attribute ca2195a4604fdb894dc6d6258d91bd9412d08914
Bool Function IsTES4Attribute(String avName) Global
  {Oblivion's attributes: FO3/FNV have none; their S.P.E.C.I.A.L. are Fallout 4's own actor values.}
  Return False
EndFunction

; fallout4: replaces IsPlayable aa142250f27c93fe7472da673997a6b6553f5cc1
Bool Function IsPlayable(Form akForm) Global
  {OBSE IsPlayable, which no FO3/FNV script calls; Fallout 4 has no playable flag to read.}
  Return akForm != None
EndFunction

; fallout4: replaces PlayerAttributeGlobal 0ea80737d3b6cbeffbd30fbfc83c6d6e3d969bfa
GlobalVariable Function PlayerAttributeGlobal(Actor akActor, String avName) Global
  {The Skyrim game-select plugin's attribute globals; Fallout 4 keeps SPECIAL as actor values.}
  Return None
EndFunction

; fallout4: replaces StageSet 912cbe155223e948dfb085ef917f0674e31d80fd
Function StageSet(Quest akQuest) Global
  {Nothing to send: TES4_StagePackageAlias hears the quest's native OnStageSet.}
EndFunction

; fallout4: replaces SetStage 4ba95a4775e32a3812aeee27a5f198e2f8857682
Bool Function SetStage(Quest akQuest, Int aiStage) Global
  {SetStage on a quest with no converted script (one that has uses its TES4SetStage). A quest that is over runs a new stage and stays stopped.}
  Bool over = !akQuest.IsRunning() && QuestOver(akQuest)
  If over && akQuest.GetStageDone(aiStage)
    Return False
  EndIf
  Bool done = akQuest.SetStage(aiStage)
  If over
    akQuest.Stop()
  EndIf
  Return done
EndFunction

; fallout4: new
Bool Function QuestOver(Quest akQuest) Global
  {Whether akQuest is finished: stopped, completed and no repeated stages. FO3/FNV SetStage leaves such a quest stopped (docs/reference/fallout_quests.md#started-again).}
  Return F3NV_Extender.QuestOver(akQuest)
EndFunction

; fallout4: replaces SpinAxis af43c210ef63528275d92db3ea0d9136c3965510
Function SpinAxis(ObjectReference akRef, Int aiAxis, Float afValue, Float afRate, ObjectReference[] akRefs, Float[] afGoals, Float afSeconds) Global
  {No Skyrim runtime DLL to hand the spin to: always the Papyrus glide.}
  If akRef != None
    GlideAxis(akRef, aiAxis, afValue, akRefs, afGoals, afSeconds)
  EndIf
EndFunction

; fallout4: replaces GlideAxis b14f5694b7663d7e233816ba93f43c87f17d0f37
Function GlideAxis(ObjectReference akRef, Int aiAxis, Float afValue, ObjectReference[] akRefs, Float[] afGoals, Float afSeconds) Global
  {The shared GlideAxis without the hand-off to the Skyrim runtime DLL.}
  If akRef == None
    Return
  EndIf
  Int slot = akRefs.Find(akRef)
  If slot < 0
    slot = akRefs.Find(None)
    If slot < 0
      slot = akRefs.Length - 1
    EndIf
    akRefs[slot] = akRef
    Int i = slot * 12
    afGoals[i] = akRef.GetPositionX()
    afGoals[i + 1] = akRef.GetPositionY()
    afGoals[i + 2] = akRef.GetPositionZ()
    afGoals[i + 3] = akRef.GetAngleX()
    afGoals[i + 4] = akRef.GetAngleY()
    afGoals[i + 5] = akRef.GetAngleZ()
    While i < slot * 12 + 6
      afGoals[i + 6] = afGoals[i]
      i += 1
    EndWhile
  EndIf
  Int b = slot * 12
  afGoals[b + aiAxis] = afValue
  Float x = afGoals[b]
  Float y = afGoals[b + 1]
  Float z = afGoals[b + 2]
  If !akRef.Is3DLoaded()
    akRef.SetPosition(x, y, z)
    akRef.SetAngle(afGoals[b + 3], afGoals[b + 4], afGoals[b + 5])
    Return
  EndIf
  If afSeconds < 0.05
    afSeconds = 0.05
  EndIf
  Float dx = x - afGoals[b + 6]
  Float dy = y - afGoals[b + 7]
  Float dz = z - afGoals[b + 8]
  Float distance = Math.sqrt(dx * dx + dy * dy + dz * dz)
  If distance < 0.005
    If Math.Floor(z * 100.0 + 0.5) % 2 == 0
      z += 0.01
    Else
      z -= 0.01
    EndIf
    distance = 0.01
  EndIf
  akRef.TranslateTo(x, y, z, NearAngle(afGoals[b + 9], afGoals[b + 3]), NearAngle(afGoals[b + 10], afGoals[b + 4]), NearAngle(afGoals[b + 11], afGoals[b + 5]), distance / afSeconds, 0.0)
EndFunction

; fallout4: new
Function FireAimed(Weapon akWeapon, ObjectReference akSource, ObjectReference[] akRefs, Float[] afGoals) Global
  {FireWeapon in a pass that glides things: a source with more than 5 degrees still to turn takes its goal's angle first, as FNV's SetAngle did at once. See docs/fork/fo4_pipeline.md#aimed-fire}
  Int b = akRefs.Find(akSource) * 12
  If akSource != None && b >= 0
    Float x = NearAngle(afGoals[b + 9], afGoals[b + 3]) - afGoals[b + 9]
    Float z = NearAngle(afGoals[b + 11], afGoals[b + 5]) - afGoals[b + 11]
    If Math.abs(x) > 5.0 || Math.abs(z) > 5.0
      akSource.StopTranslation()
      akSource.SetAngle(afGoals[b + 3], afGoals[b + 4], afGoals[b + 5])
    EndIf
  EndIf
  akWeapon.Fire(akSource)
EndFunction

; fallout4: new
Faction Function _PlayerEnemyFaction() Global
  {FalloutHelpers.esl's F3NV_PlayerFoe (0xC04): its sole relation is Enemy of F3NV_PlayerSide (_PlayerSideFaction), which only the player joins. Not Fallout4.esm's PlayerEnemyFaction, an Enemy of all PlayerFaction, which FO3/FNV NPCs share with the player (Andy, the Vault 101 family). Skyrim's WIPlayerEnemyFaction in the shared helpers. See docs/fork/fo4_pipeline.md#fight-ends}
  Return Game.GetFormFromFile(0x00000C04, "FalloutHelpers.esl") as Faction
EndFunction

; fallout4: new
Faction Function _PlayerSideFaction() Global
  {FalloutHelpers.esl's F3NV_PlayerSide (0xC05): the player's side of a scripted fight, the Enemy of _PlayerEnemyFaction.}
  Return Game.GetFormFromFile(0x00000C05, "FalloutHelpers.esl") as Faction
EndFunction

; fallout4: new
Function UseWeapon(Actor akActor, ObjectReference akTarget, Package akPackage, F3NV_ScriptPackages akPackages) Global
  {FNV UseWeapon: akActor runs akPackage, the Use Weapon package the build made from the call, as a script package until its shots are fired (F3NV_UseWeaponPackage takes it back out); the package shoots akActor's linked ref on FalloutHelpers.esl's F3NV_UseWeaponTarget (0xC06), set to akTarget here. See docs/fork/fo4_pipeline.md#script-use-weapon}
  If akActor == None || akPackage == None || akPackages == None
    Return
  EndIf
  akPackages.Arm(akActor, akPackage)
  akActor.SetLinkedRef(akTarget, Game.GetFormFromFile(0x00000C06, "FalloutHelpers.esl") as Keyword)
  akPackages.Add(akActor, akPackage)
EndFunction

; fallout4: new
Function _LeavePlayerFight(Actor akActor) Global
  {akActor leaves the scripted fight on the player: _PlayerEnemyFaction, and Fallout4.esm's PlayerEnemyFaction (0x106C2F), which builds before f3nv-0.18 put attackers in and saves keep.}
  Faction foe = _PlayerEnemyFaction()
  If foe
    akActor.RemoveFromFaction(foe)
  EndIf
  akActor.RemoveFromFaction(Game.GetFormFromFile(0x00106C2F, "Fallout4.esm") as Faction)
EndFunction

; fallout4: new
Function PushActorAway(ObjectReference akSource, Actor akTarget, Float afForce) Global
  {FNV's PushActorAway. Fallout 4 never ragdolls the player by script (every vanilla push is the player's on an NPC) and its get-up can drop the player through the ground, so the player is staggered as Fallout4.esm's PerkStagger (0x1D33D6) does; anyone else is pushed as FNV does for afForce. See docs/fork/fo4_pipeline.md#attack-spells}
  If akSource == None || akTarget == None
    Return
  EndIf
  Bool staggered = akTarget == Game.GetPlayer()
  Float force = PushForce(akTarget, afForce)
  If Tracing()
    TraceWrite("push", TraceName(akSource) + "|" + TraceName(akTarget) + "|" + afForce + "|force " + force + "|staggered " + staggered)
  EndIf
  If staggered
    (Game.GetFormFromFile(0x001D33D6, "Fallout4.esm") as Spell).Cast(akSource, akTarget)
  Else
    akSource.PushActorAway(akTarget, force)
  EndIf
EndFunction

; fallout4: new
Float Function PushForce(Actor akTarget, Float afForce) Global
  {The push FO3/FNV's PushActorAway gives n = afForce, (fKnockbackAgilBase 1 + fKnockbackAgilMult -0.008 x Agility x 10) x (fKnockbackDamageBase 50 + fKnockbackDamageMult 10 x n), uncapped, in Fallout 4's physics unit, ten of theirs. See docs/reference/fallout_hit_reactions.md#push-units}
  Float agility = akTarget.GetValue(AV("Agility"))
  Return (1.0 - 0.08 * agility) * (5.0 + (afForce as Int))
EndFunction

; fallout4: replaces ForceCombatNow 8c58cc5780a8af03fadc8b3d12810637906ad569
Bool Function ForceCombatNow(Actor akAttacker, Actor akTarget, Faction akAttackers, Faction akVictims, Bool abAdd = False) Global
  {The shared ForceCombatNow; a fight with the player puts the other actor in _PlayerEnemyFaction, and an NPC's fight on the player brings in its allies (RallyAllies).}
  If akAttacker == None || akTarget == None || akAttacker.IsDead() || akTarget.IsDead()
    Return False
  EndIf
  Actor player = Game.GetPlayer()
  If akAttackers != None && akVictims != None
    player.RemoveFromFaction(akAttackers)
    player.RemoveFromFaction(akVictims)
  EndIf
  If akTarget == player || akAttacker == player
    player.AddToFaction(_PlayerSideFaction())
    If akTarget == player
      akAttacker.AddToFaction(_PlayerEnemyFaction())
    Else
      akTarget.AddToFaction(_PlayerEnemyFaction())
    EndIf
  ElseIf akAttackers != None && akVictims != None
    akAttacker.AddToFaction(akAttackers)
    akTarget.AddToFaction(akVictims)
  EndIf
  If akAttacker.GetValue(TES4Polyfill.AV("Aggression")) < 1.0
    akAttacker.SetValue(TES4Polyfill.AV("Aggression"), 1)
  EndIf
  If !abAdd && akAttacker.IsInCombat() && akAttacker.GetCombatTarget() != akTarget
    StandDown(akAttacker)
  EndIf
  akAttacker.StartCombat(akTarget)
  If akAttacker.IsChild() && F4SE.GetPluginVersion("F3NV") >= 4
    F3NV_Combat.KeepFighting(akAttacker, True)
  EndIf
  If Tracing()
    Var[] watched = new Var[1]
    watched[0] = akAttacker
    Utility.CallGlobalFunctionNoWait("TES4Polyfill", "WatchFight", watched)
  EndIf
  If akTarget == player
    Var[] args = new Var[2]
    args[0] = akAttacker
    args[1] = akTarget
    Utility.CallGlobalFunctionNoWait("TES4Polyfill", "RallyAllies", args)
  EndIf
  Return True
EndFunction

; fallout4: new
Function WatchFight(Actor akActor) Global
  {Tracing only: an actor a converted script sent into a fight, each second for 60 s: package, combat state (0 none, 1 combat, 2 searching) and target, IsChild (FO4's combat tree makes a child flee), cell and position. See docs/fork/fo4_pipeline.md#child-flee}
  Int second = 0
  While second < 60 && akActor && !akActor.IsDead()
    TraceWrite("fight", TraceName(akActor) + "|" + second + " s|" + akActor.GetCurrentPackage() + "|state " + akActor.GetCombatState() + "|target " + akActor.GetCombatTarget() + "|child " + akActor.IsChild() + "|" + akActor.GetParentCell() + "|" + (akActor.GetPositionX() as Int) + "," + (akActor.GetPositionY() as Int) + "," + (akActor.GetPositionZ() as Int))
    If second % 5 == 0
      TraceNearby(akActor, "fight " + second + " s")
    EndIf
    Utility.Wait(1.0)
    second += 1
  EndWhile
EndFunction

; fallout4: new
Function RallyAllies(Actor akAttacker, Actor akPlayer) Global
  {FNV's combat group on a scripted StartCombat player: every loaded actor near akAttacker that _Assists it joins the fight, hating the player as akAttacker does and marked _RalliedFaction, so EndCombat stands it down with akAttacker. Fallout 4 brings none in. See docs/fork/fo4_pipeline.md#allies-join}
  Int[] types = ActorTypes()
  ActorValue assistance = TES4Polyfill.AV("Assistance")
  Faction hatesPlayer = _PlayerEnemyFaction()
  Faction rallied = _RalliedFaction()
  Int joined = 0
  Int t = 0
  While t < types.Length
    ObjectReference[] found = akAttacker.FindAllReferencesWithKeyword(Game.GetFormFromFile(types[t], "Fallout4.esm"), 8192.0)
    Int i = 0
    While i < found.Length
      Actor a = found[i] as Actor
      If _Assists(a, akAttacker, akPlayer, assistance)
        a.AddToFaction(hatesPlayer)
        If rallied
          a.AddToFaction(rallied)
        EndIf
        a.StartCombat(akPlayer)
        joined += 1
      EndIf
      i += 1
    EndWhile
    t += 1
  EndWhile
  If Tracing()
    TraceWrite("rally", TraceName(akAttacker) + "|" + joined + " joined")
  EndIf
EndFunction

; fallout4: new
Bool Function _Assists(Actor akHelper, Actor akAttacker, Actor akPlayer, ActorValue akAssistance) Global
  {Whether akHelper helps akAttacker fight akPlayer as FNV's AI does: alive, not yet fighting, not the player's teammate, akAttacker's Ally (Assistance Helps Allies or more) or Friend (Helps Friends and Allies), neither Ally nor Friend of the player, and seeing one of the two.}
  If !akHelper || akHelper == akAttacker || akHelper == akPlayer || akHelper.IsDead() || akHelper.IsInCombat() || akHelper.IsPlayerTeammate()
    Return False
  EndIf
  Int reaction = akHelper.GetFactionReaction(akAttacker)
  If reaction < 2 || akHelper.GetValue(akAssistance) < reaction - 1 || akHelper.GetFactionReaction(akPlayer) >= 2
    Return False
  EndIf
  Return akAttacker.IsDetectedBy(akHelper) || akPlayer.IsDetectedBy(akHelper)
EndFunction

; fallout4: replaces EndCombat d99861d03328f154627388185c6ee598b4e39cea
Function EndCombat(Actor akActor, Faction akAttackers) Global
  {The shared EndCombat; the player-hating membership it clears is _PlayerEnemyFaction, and a child's fight mark (F3NV_Combat) is cleared. The actor's alarms stop with its combat; when it was fighting the player, the allies RallyAllies brought in stand down and the player's alarms stop, as vanilla's GenericBrawlScript ends a fight. See docs/fork/fo4_pipeline.md#fight-ends}
  If akActor == None
    Return
  EndIf
  Actor player = Game.GetPlayer()
  Faction hatesPlayer = _PlayerEnemyFaction()
  Bool onPlayer = akActor.GetCombatTarget() == player || (hatesPlayer && akActor.IsInFaction(hatesPlayer))
  If akActor.IsChild() && F4SE.GetPluginVersion("F3NV") >= 4
    F3NV_Combat.KeepFighting(akActor, False)
  EndIf
  If akAttackers != None
    akActor.RemoveFromFaction(akAttackers)
  EndIf
  _LeavePlayerFight(akActor)
  akActor.StopCombat()
  akActor.StopCombatAlarm()
  If onPlayer
    StandDownRallied(akActor)
    player.StopCombatAlarm()
  EndIf
EndFunction

; fallout4: new
Faction Function _RalliedFaction() Global
  {FalloutHelpers.esl's F3NV_Rallied (0xC03): the actors RallyAllies brought into a fight on the player.}
  Return Game.GetFormFromFile(0x00000C03, "FalloutHelpers.esl") as Faction
EndFunction

; fallout4: new
Function StandDownRallied(Actor akActor) Global
  {The actors RallyAllies brought into akActor's fight on the player leave it with akActor: loaded within 8192 units, in _RalliedFaction, akActor's Ally or Friend. See docs/fork/fo4_pipeline.md#fight-ends}
  Faction rallied = _RalliedFaction()
  If !rallied
    Return
  EndIf
  Int[] types = ActorTypes()
  Int left = 0
  Int t = 0
  While t < types.Length
    ObjectReference[] found = akActor.FindAllReferencesWithKeyword(Game.GetFormFromFile(types[t], "Fallout4.esm"), 8192.0)
    Int i = 0
    While i < found.Length
      Actor a = found[i] as Actor
      If a && a.IsInFaction(rallied) && a.GetFactionReaction(akActor) >= 2
        a.RemoveFromFaction(rallied)
        _LeavePlayerFight(a)
        a.StopCombat()
        a.StopCombatAlarm()
        left += 1
      EndIf
      i += 1
    EndWhile
    t += 1
  EndWhile
  If Tracing()
    TraceWrite("standdown", TraceName(akActor) + "|" + left + " rallied left")
  EndIf
EndFunction

; fallout4: replaces _GameDays f993f580406339b2a1b35677df01e62577eef652
Float Function _GameDays(Float afSeconds) Global
  {Real seconds as game days at the running timescale: Fallout4.esm's TimeScale (0x3A), 20 when unreadable.}
  GlobalVariable ts = Game.GetFormFromFile(0x0000003A, "Fallout4.esm") as GlobalVariable
  Float scale = 20.0
  If ts != None && ts.GetValue() > 0.0
    scale = ts.GetValue()
  EndIf
  Return afSeconds * scale / 86400.0
EndFunction

; fallout4: new
Function StartForObjective(Quest akQuest) Global
  {FO3/FNV SetObjectiveDisplayed/Completed on a quest not started yet kept the objective (a line shows it, then sets the stage that starts the quest); FO4 drops it, so the quest is started first. A completed quest is left alone.}
  If akQuest && !akQuest.IsRunning() && !akQuest.IsCompleted()
    akQuest.Start()
  EndIf
EndFunction

; fallout4: new
Function SayWhenFree(ObjectReference akSpeaker, Topic akTopic, ObjectReference akTarget, Form akVoice = None, Bool abInHead = False) Global
  {FO3/FNV Say/SayTo: says once the speaker's current line is over, waiting at most 20 s. FO4 drops a line said while one plays (a SayTo in a line's end result), FNV queued it.
  FO4's Say leaves a line's Target tests unanswered, so the converted lines test the speaker's F3NV_SayTarget linked reference (FalloutHelpers.esl 0xC02), set here to akTarget (docs/fork/fo4_pipeline.md#say-target).
  FNV's Say began its line, begin result included, before returning; FO4's returns at once and queues every Say asked for until the line begins. So the speaker is claimed (SayLine's Variable07/08) until LineBegan marks the line begun (Variable09, 2 s at most) and its begin result has had a moment to run: a second ask meanwhile (a trigger's OnTrigger loop polling what that result settles) is the same ask and is dropped, where it would play the topic's next line.
  The call is counted while it runs (F3NV_State.SayAsked) for SaysSettled, when the speaker can play a line (CanSayNow).
  akVoice: the placed actor or actor base a thing says the line as, abInHead: heard at the player. Such a line from an actor who is not loaded (a suit's voice in a holding cell) is said by a marker at the player, as FO4 only lets a loaded actor speak. See docs/fork/fo4_pipeline.md#said-as}
  If !akSpeaker
    Return
  EndIf
  If akVoice && akSpeaker as Actor && !akSpeaker.Is3DLoaded()
    akVoice = akSpeaker
    akSpeaker = Game.GetPlayer().PlaceAtMe(Game.GetForm(0x3B))
  EndIf
  F3NV_State remembered = None
  If CanSayNow(akSpeaker)
    remembered = SourceState()
  EndIf
  If remembered
    remembered.SayAsked(1)
  EndIf
  _AskSay(akSpeaker, akTopic, akTarget, akVoice, abInHead)
  If remembered
    remembered.SayAsked(-1)
  EndIf
EndFunction

; fallout4: new
Bool Function CanSayNow(ObjectReference akSpeaker) Global
  {Whether akSpeaker's 3D is loaded: an unloaded speaker's Say never begins (traced "not started"), so its line cannot end inside the block that asked it, and its asks hold nothing for SaysSettled. See docs/fork/fo4_pipeline.md#says-settled}
  Return akSpeaker && akSpeaker.Is3DLoaded()
EndFunction

; fallout4: new
Bool Function HoldSays(Bool abHeld, ObjectReference akSpeaker) Global
  {Before a converted block's ask for a line from akSpeaker: the block holds the count SaysSettled waits on from its first ask whose speaker can play a line (CanSayNow) until ReleaseSays, as FO3/FNV ran the block to its end before any line it asked for could end. Whether it holds. See docs/fork/fo4_pipeline.md#says-settled}
  If abHeld || !CanSayNow(akSpeaker)
    Return abHeld
  EndIf
  F3NV_State remembered = SourceState()
  If remembered
    remembered.SayAsked(1)
  EndIf
  Return True
EndFunction

; fallout4: new
Function ReleaseSays(Bool abHeld) Global
  {As a converted block returns: its hold (HoldSays) given back when abHeld.}
  If abHeld
    F3NV_State remembered = SourceState()
    If remembered
      remembered.SayAsked(-1)
    EndIf
  EndIf
EndFunction

; fallout4: new
Function SaysSettled() Global
  {A line's end result first waits (10 real seconds at most) while a script is still inside SayWhenFree: FO3/FNV's Say returned before any line could end, so a script saying several lines set its own state before their results ran (CG02's party intro clears its timer after six Says; Dad's short line restarts it). See docs/fork/fo4_pipeline.md#says-settled}
  F3NV_State remembered = SourceState()
  Float within = _GameDays(10.0)
  Float stop = Utility.GetCurrentRealTime() + 10.0
  While remembered && remembered.SaysPending(within) && Utility.GetCurrentRealTime() < stop
    Utility.Wait(0.05)
  EndWhile
EndFunction

; fallout4: new
Function _AskSay(ObjectReference akSpeaker, Topic akTopic, ObjectReference akTarget, Form akVoice, Bool abInHead) Global
  {SayWhenFree's ask, uncounted. Its waits are capped in real seconds (Utility.GetCurrentRealTime). See docs/fork/fo4_pipeline.md#far-off-lines}
  Actor a = akSpeaker as Actor
  ActorValue claim = AV("Variable07")
  ActorValue deadline = AV("Variable08")
  ActorValue begun = AV("Variable09")
  If a && (a as Form).GetFormID() != 0x14
    Float now = Utility.GetCurrentGameTime()
    If a.GetValue(claim) > 0.0 && now < a.GetValue(deadline)
      TraceSay(akSpeaker, akTopic, "dropped")
      Return
    EndIf
    Float token = Utility.RandomFloat(1.0, 1000000.0)
    a.SetValue(claim, token)
    a.SetValue(deadline, now + _GameDays(5.0))
    Utility.Wait(0.0)
    If a.GetValue(claim) != token
      TraceSay(akSpeaker, akTopic, "dropped")
      Return
    EndIf
  Else
    a = None
  EndIf
  Float stop = Utility.GetCurrentRealTime() + 20.0
  While a && a.IsTalking() && Utility.GetCurrentRealTime() < stop
    Utility.Wait(0.05)
  EndWhile
  If a
    a.SetValue(begun, 0.0)
  EndIf
  TraceSay(akSpeaker, akTopic, "asked")
  Keyword sayTarget = Game.GetFormFromFile(0xC02, "FalloutHelpers.esl") as Keyword
  If akVoice && !a
    Actor voice = akVoice as Actor
    If !voice
      voice = akSpeaker.PlaceAtMe(akVoice, 1, False, True) as Actor
    EndIf
    voice.SetLinkedRef(akTarget, sayTarget)
    akSpeaker.Say(akTopic, voice, abInHead, akTarget)
    If voice != akVoice
      voice.Delete()
    EndIf
    Return
  EndIf
  akSpeaker.SetLinkedRef(akTarget, sayTarget)
  akSpeaker.Say(akTopic, None, False, akTarget)
  If a
    Float pause = 0.05
    If !CanSayNow(akSpeaker)
      pause = 0.5
    EndIf
    stop = Utility.GetCurrentRealTime() + 2.0
    While a.GetValue(begun) == 0.0 && Utility.GetCurrentRealTime() < stop
      Utility.Wait(pause)
    EndWhile
    If a.GetValue(begun) == 0.0
      TraceSay(akSpeaker, akTopic, "not started")
    Else
      TraceSay(akSpeaker, akTopic, "started")
    EndIf
    Utility.Wait(0.25)
    a.SetValue(claim, 0.0)
  EndIf
EndFunction

; fallout4: new
Bool Function SayBegan(ObjectReference akSpeaker) Global
  {Whether the line akSpeaker was last asked for (SayWhenFree) began: LineBegan marks it in Variable09.}
  Actor a = akSpeaker as Actor
  Return a && a.GetValue(AV("Variable09")) != 0.0
EndFunction

; fallout4: new
Bool Function Tracing() Global
  {Whether the empty F3NV_Trace.esl is enabled (MO2's F3NV - Trace mod): the Trace* functions below write only then. Not the TES4Trace global: setting it from the console froze the main menu 85 s, and a save keeps its value. See docs/fork/fo4_pipeline.md#trace}
  Return Game.IsPluginInstalled("F3NV_Trace.esl")
EndFunction

; fallout4: new
Bool Function InMenuMode() Global
  {FO3/FNV menu mode: a pausing menu is open (our level-up, tag and trait menu pauses), SleepWaitMenu (FO3/FNV MenuMode 1012), or a character menu (SPECIAL, LevelUpMenu before ours replaces it, the face) that FO4 does not count as one. The F3NV plugin (version 21 and up) answers in one call.}
  If F4SE.GetPluginVersion("F3NV") >= 21
    Return F3NV_Busy.Now() % 2 == 1
  EndIf
  Return Utility.IsInMenuMode() || UI.IsMenuOpen("SleepWaitMenu") || UI.IsMenuOpen("SPECIALMenu") || UI.IsMenuOpen("LevelUpMenu") || UI.IsMenuOpen("LooksMenu")
EndFunction

; fallout4: new
Bool Function OpeningHeld() Global
  {Whether an add-on's startup script still waits for the source game's opening to end (F3NV_PlayerControls.OpeningHeld). See docs/fork/fo4_pipeline.md#opening-hold}
  F3NV_PlayerControls controls = Controls()
  Return controls && controls.OpeningHeld()
EndFunction

; fallout4: new
Bool Function MenuMode(Int aiMenu = 0) Global
  {FO3/FNV MenuMode <id>: the dialogue menu (1009) while the player talks, else any menu (InMenuMode); Papyrus cannot tell the other menus apart.}
  If aiMenu == 1009
    Return PlayerIsInDialogue()
  EndIf
  Return InMenuMode()
EndFunction

; fallout4: new
Bool Function MenuFrame() Global
  {The frames FO3/FNV ran a bare MenuMode block on: a menu or dialogue, a menu there (Busy), or a race menu skipped because Fallout 4's character creation stood in for it. See docs/commentary/script_convert.md#bare-menumode-on-fallout-4}
  Return Busy() != 0 || Controls().RaceMenuSkipping()
EndFunction

; fallout4: new
F3NV_PlayerControls Function Controls() Global
  {The helper plugin's player controls quest (F3NV_PlayerControls).}
  Return Game.GetFormFromFile(0x900, "FalloutHelpers.esl") as F3NV_PlayerControls
EndFunction

; fallout4: new
Int Function SexButton(Int aiMale, Int aiFemale) Global
  {A box that picks the player's sex, answered without showing it: aiFemale for a female player, else aiMale. Fallout 4's character creation chose the sex. See docs/fork/fo4_pipeline.md#character-creation}
  If Game.GetPlayer().GetLeveledActorBase().GetSex() == 1
    Return aiFemale
  EndIf
  Return aiMale
EndFunction

; fallout4: new
Function TraceWrite(String asKind, String asText) Global
  {One trace line for tools/validate/fo4_trace.py: TES4TRACE|real time|kind|text.}
  Debug.Trace("TES4TRACE|" + Utility.GetCurrentRealTime() + "|" + asKind + "|" + asText)
EndFunction

; fallout4: new
Function RewardXP(Int aiAmount) Global
  {FO3/FNV RewardXP: aiAmount XP to the player, traced with the script stack that gave it.}
  If Tracing()
    Debug.TraceStack("TES4TRACE|" + Utility.GetCurrentRealTime() + "|xp|" + aiAmount)
  EndIf
  Game.RewardPlayerXP(aiAmount)
EndFunction

; fallout4: new
Function ModKarma(GlobalVariable akKarma, Float afAmount) Global
  {FO3/FNV RewardKarma (and a Karma actor value change): the karma global moved by afAmount, traced as its change and new value.}
  If !akKarma
    Return
  EndIf
  akKarma.Mod(afAmount)
  If Tracing()
    TraceWrite("karma", "" + afAmount + "|" + akKarma.GetValue())
  EndIf
EndFunction

; fallout4: new
Function SetKarma(GlobalVariable akKarma, Float afValue) Global
  {FO3/FNV setting the Karma actor value: the karma global set to afValue, traced as the change and new value.}
  If !akKarma
    Return
  EndIf
  Float before = akKarma.GetValue()
  akKarma.SetValue(afValue)
  If Tracing()
    TraceWrite("karma", "" + (afValue - before) + "|" + afValue)
  EndIf
EndFunction

; fallout4: new
Function TraceItem(String asVerb, Form akItem, Int aiCount) Global
  {A converted script giving the player an item or taking one (asVerb added/removed; aiCount -1 when not a plain number).}
  If Tracing()
    TraceWrite("item", asVerb + "|" + akItem + "|" + aiCount)
  EndIf
EndFunction

; fallout4: new
String Function TraceName(ObjectReference akRef) Global
  {A reference for a trace line: the reference with its display name (F4SE), or None.}
  If akRef == None
    Return "None"
  EndIf
  Return "" + akRef + " '" + akRef.GetDisplayName() + "'"
EndFunction

; fallout4: new
Function TraceStage(Quest akQuest, Int aiStage, Bool abSet) Global
  {A converted SetStage: the quest, the stage asked for, whether it was set, and the stage it is at after.}
  If Tracing()
    TraceWrite("stage", "" + akQuest + "|" + aiStage + "|" + abSet + "|" + akQuest.GetStage())
  EndIf
EndFunction

; fallout4: new
Function TraceQuestStart(Quest akQuest, String asWhen) Global
  {A converted StartQuest (TES4Start), asked or returned, and whether the quest now runs.}
  If Tracing()
    TraceWrite("quest start", "" + akQuest + "|" + asWhen + "|running " + akQuest.IsRunning())
  EndIf
EndFunction

; fallout4: new
String Function TracePass(ScriptObject akOwner, String asLast, String asNow) Global
  {A quest poll pass: held (menu, dialogue, overlap, stopped) or ran; written only when it differs from asLast. Returns asNow.}
  If asNow != asLast && Tracing()
    TraceWrite("pass", "" + akOwner + "|" + asNow)
  EndIf
  Return asNow
EndFunction

; fallout4: new
Function TraceMessage(Message akMsg, String asWhen, Int aiButton) Global
  {A converted message box, shown or answered, with the button pressed (-1 before).}
  If Tracing()
    TraceWrite("message", "" + akMsg + "|" + asWhen + "|" + aiButton)
  EndIf
EndFunction

; fallout4: new
Function TraceValue(ScriptObject akOwner, String asVar, Float afValue) Global
  {A converted script variable after an atomic add (atomic_adds): its owner, name and new value.}
  If Tracing()
    TraceWrite("value", "" + akOwner + "|" + asVar + "|" + afValue)
  EndIf
EndFunction

; fallout4: new
Bool Function SetLineMirror(GlobalVariable akGlobal, Float afValue) Global
  {A converted write of the mirror global of a quest variable only lines test: when the value changes it is set and traced. True when it changed. No package reads it, so no actor re-evaluates: that would end a creature's warning (its temporary Guard package) and start it over.}
  If !akGlobal || akGlobal.GetValue() == afValue
    Return False
  EndIf
  akGlobal.SetValue(afValue)
  If Tracing()
    TraceWrite("global", "" + akGlobal + "|" + akGlobal.GetValue())
  EndIf
  Return True
EndFunction

; fallout4: new
Function SetMirror(GlobalVariable akGlobal, Float afValue) Global
  {SetLineMirror of a quest variable a package tests: when it changes, the actors near the player re-evaluate their packages, whose conditions may read it, instead of waiting for their next check (fEvaluatePackageTimer, 15 s).}
  If SetLineMirror(akGlobal, afValue)
    Utility.CallGlobalFunctionNoWait("TES4Polyfill", "EvaluateNearby", new Var[0])
  EndIf
EndFunction

; fallout4: new
Int[] Function ActorTypes() Global
  {Fallout4.esm's ActorType keywords a search for nearby actors walks: NPC 0x13794, Creature 0x13795, Robot 0x2CB73, SuperMutant 0x6D7B6.}
  Int[] types = new Int[4]
  types[0] = 79764
  types[1] = 79765
  types[2] = 183155
  types[3] = 448438
  Return types
EndFunction

; fallout4: new
Function EvaluateNearby() Global
  {EvaluatePackage on every living loaded NPC, creature, robot and super mutant (ActorTypes) within 8192 units of the player.}
  Int[] types = ActorTypes()
  Actor player = Game.GetPlayer()
  Int t = 0
  Int count = 0
  While t < types.Length
    ObjectReference[] found = player.FindAllReferencesWithKeyword(Game.GetFormFromFile(types[t], "Fallout4.esm"), 8192.0)
    Int i = 0
    While i < found.Length
      Actor a = found[i] as Actor
      If a && a != player && !a.IsDead()
        a.EvaluatePackage()
        count += 1
      EndIf
      i += 1
    EndWhile
    t += 1
  EndWhile
  If Tracing()
    TraceWrite("evaluate", "nearby|" + count + " actors")
  EndIf
EndFunction

; fallout4: new
Function EvaluateAfterScene(Scene akScene, Actor akSpeaker, Actor akListener) Global
  {Once `akScene` stops playing, both its actors re-evaluate their packages, as FNV actors resume their AI when a conversation ends.}
  Int waited = 0
  While akScene.IsPlaying() && waited < 600
    Utility.Wait(0.5)
    waited += 1
  EndWhile
  If akSpeaker
    akSpeaker.EvaluatePackage()
  EndIf
  If akListener
    akListener.EvaluatePackage()
  EndIf
  If Tracing()
    TraceWrite("evaluate", "scene ended|" + akScene + "|" + (waited * 0.5) + " s|" + akSpeaker + "|" + akListener)
  EndIf
EndFunction

; fallout4: new
Function ResetAI(Actor akActor) Global
  {FO3/FNV ResetAI: EvaluatePackage with Fallout 4's own AI reset, which drops the package the actor runs first. A plain one keeps a Continue If PC Near package while the player is in its cell (Sunny Smiles at the well). While the actor talks with the player it waits for the talk to end.
  See: docs/fork/fo4_pipeline.md#reset-ai}
  If akActor && akActor.IsInDialogueWithPlayer()
    EvaluatePackage(akActor)
    Var[] args = new Var[1]
    args[0] = akActor
    Utility.CallGlobalFunctionNoWait("TES4Polyfill", "ResetAfterTalk", args)
  Else
    Reevaluate(akActor, True)
  EndIf
EndFunction

; fallout4: new
Function ResetAfterTalk(Actor akActor) Global
  {ResetAI once akActor's talk with the player is over (10 minutes at most).}
  Int tries = 0
  While akActor.IsInDialogueWithPlayer() && tries < 1200
    Utility.Wait(0.5)
    tries += 1
  EndWhile
  Reevaluate(akActor, True)
EndFunction

; fallout4: new
Function EndIdleOver(Actor akActor, Package akPackage, Float afSeconds) Global
  {The end of an OnEnd fragment whose finished package waits for its end idle, afSeconds long: Fallout 4 never sees that idle end and keeps akActor on akPackage, so after that time its packages are evaluated again, as FO3/FNV do once the idle is over.
  See: docs/fork/fo4_pipeline.md#end-idle-hold}
  Utility.Wait(afSeconds)
  If akActor && !akActor.IsDead() && akActor.GetCurrentPackage() == akPackage
    EvaluatePackage(akActor)
    If Tracing()
      TraceWrite("endidle", TraceName(akActor) + "|" + akPackage + "|over after " + afSeconds + " s")
    EndIf
  EndIf
EndFunction

; fallout4: replaces EvaluatePackage ba89cdc2c092d9ad43701c327df7a47fa69051ca
Function EvaluatePackage(Actor akActor) Global
  {FO3/FNV EvaluatePackage (evp).}
  Reevaluate(akActor, False)
EndFunction

; fallout4: new
Function Reevaluate(Actor akActor, Bool abResetAI) Global
  {FO3/FNV EvaluatePackage, or ResetAI with abResetAI: the actor's packages are evaluated again, and an NPC chat it is in (NpcChat) stops if that moves it to another package (EndChatOnNewPackage), as FO3/FNV keep a conversation in its actors' Dialogue package and end it with that package.
  See: docs/fork/fo4_pipeline.md#evp-ends-npc-chats}
  If !akActor
    Return
  EndIf
  Scene chat = NpcChat(akActor)
  Package before = akActor.GetCurrentPackage()
  akActor.EvaluatePackage(abResetAI)
  If chat
    Var[] args = new Var[3]
    args[0] = chat
    args[1] = akActor
    args[2] = before
    Utility.CallGlobalFunctionNoWait("TES4Polyfill", "EndChatOnNewPackage", args)
  EndIf
EndFunction

; fallout4: new
Quest Function PlayingQuest(Scene akScene) Global
  {The quest owning akScene while it plays, else None: every read of an actor's scene goes through here. It answers only from what the scene's fragments recorded (F3NV_State.PlayingOwner; every converted dialogue scene records), with no cast or call on it, as its script object unbinds when it ends.
  See: docs/commentary/script_convert.md#unbound-current-scene}
  If !akScene
    Return None
  EndIf
  Return SourceState().PlayingOwner(akScene)
EndFunction

; fallout4: new
Scene Function CurrentScene(ObjectReference akRef) Global
  {akRef's current scene while it plays (PlayingQuest), else None. A scene not recorded has just ended or is about to begin, and a conversation's next scene may follow it: read again every 0.1 s, up to 0.5 s.}
  Scene current = akRef.GetCurrentScene()
  Int tries = 0
  While current && !PlayingQuest(current) && tries < 5
    Utility.Wait(0.1)
    current = akRef.GetCurrentScene()
    tries += 1
  EndWhile
  If PlayingQuest(current)
    Return current
  EndIf
  Return None
EndFunction

; fallout4: new
Scene Function NpcChat(Actor akActor) Global
  {The scene akActor is in when it is an FO3/FNV chat between two NPCs: its quest's Speaker (alias 0) and Listener (alias 1000) both hold an NPC in that scene, akActor one of them. None otherwise.}
  Scene chat = CurrentScene(akActor)
  Quest owner = PlayingQuest(chat)
  If !owner
    Return None
  EndIf
  ReferenceAlias speaker = owner.GetAlias(0) as ReferenceAlias
  ReferenceAlias listener = owner.GetAlias(1000) as ReferenceAlias
  If !speaker || !listener
    Return None
  EndIf
  ObjectReference other = listener.GetReference()
  If other == akActor
    other = speaker.GetReference()
  ElseIf speaker.GetReference() != akActor
    Return None
  EndIf
  If !other || other == Game.GetPlayer() || other.GetCurrentScene() != chat
    Return None
  EndIf
  Return chat
EndFunction

; fallout4: new
Function EndChatOnNewPackage(Scene akChat, Actor akActor, Package akBefore) Global
  {After EvaluatePackage on akActor: if within 1 s its package is no longer akBefore while akChat (its NPC chat) still plays with it, the chat stops.}
  Int tries = 0
  While tries < 5 && PlayingQuest(akChat) && akActor.GetCurrentScene() == akChat
    If akActor.GetCurrentPackage() != akBefore
      akChat.Stop()
      If Tracing()
        TraceWrite("chatend", TraceName(akActor) + "|" + akChat + "|" + akBefore + " -> " + akActor.GetCurrentPackage())
      EndIf
      Return
    EndIf
    Utility.Wait(0.25)
    tries += 1
  EndWhile
EndFunction

; fallout4: new
Function TraceLine(ObjectReference akSpeaker, String asInfo, String asWhen) Global
  {A converted line beginning or ending (asWhen: begin, end, or end goodbye for an FNV Goodbye line), traced by TraceLineNow on its own thread: its many native calls took 2 s, and the line's own result script ran only after them.
  See: docs/fork/fo4_pipeline.md#dialogue-trace}
  If Tracing()
    Var[] args = new Var[3]
    args[0] = akSpeaker
    args[1] = asInfo
    args[2] = asWhen
    Utility.CallGlobalFunctionNoWait("TES4Polyfill", "TraceLineNow", args)
  EndIf
EndFunction

; fallout4: new
Function TraceLineNow(ObjectReference akSpeaker, String asInfo, String asWhen) Global
  {TraceLine's trace: the speaker, the FNV INFO's FormID, the speaker's scene, whether it talks with the player, its package, furniture and heading to the player, then the actors nearby (TraceNearby).}
  If akSpeaker
    Actor a = akSpeaker as Actor
    String talk = ""
    If a
      talk = "|scene " + a.GetCurrentScene() + "|talking " + a.IsInDialogueWithPlayer() + "|package " + a.GetCurrentPackage() + "|furniture " + a.GetFurnitureReference() + "|heading to player " + (a.GetHeadingAngle(Game.GetPlayer()) as Int)
    EndIf
    TraceWrite("line", TraceName(akSpeaker) + "|" + asInfo + "|" + asWhen + talk)
    TraceNearby(akSpeaker, asInfo)
  EndIf
EndFunction

; fallout4: new
Function TraceNearby(ObjectReference akCenter, String asWhy) Global
  {Tracing only: akCenter's position as a "nearby ... center" line, then each loaded actor within 4096 units of it: why, package, combat state (0 none, 1 combat, 2 searching), target, position and distances (TracePlace), so a trace shows what bystanders do and where during a talk or a fight. See docs/fork/fo4_pipeline.md#fight-ends}
  TraceWrite("nearby", asWhy + "|center " + TraceName(akCenter) + "|" + TracePlace(akCenter as Actor, akCenter))
  Int[] types = ActorTypes()
  Int t = 0
  While t < types.Length
    ObjectReference[] found = akCenter.FindAllReferencesWithKeyword(Game.GetFormFromFile(types[t], "Fallout4.esm"), 4096.0)
    Int i = 0
    While i < found.Length
      Actor a = found[i] as Actor
      If a && !a.IsDead() && a != akCenter
        TraceWrite("nearby", asWhy + "|" + TraceName(a) + "|" + a.GetCurrentPackage() + "|state " + a.GetCombatState() + "|target " + TraceName(a.GetCombatTarget()) + "|" + TracePlace(a, a))
      EndIf
      i += 1
    EndWhile
    t += 1
  EndWhile
EndFunction

; fallout4: new
Function TraceCombat() Global
  {Tracing only: while the player is in combat, the TraceNearby lines around the player (F3NV_CombatTrace runs it every few seconds), so a fight nothing scripted shows where everyone stands. See docs/fork/fo4_pipeline.md#trace}
  Actor player = Game.GetPlayer()
  If Tracing() && player.IsInCombat()
    TraceNearby(player, "combat")
  EndIf
EndFunction

; fallout4: new
String Function TracePlace(Actor akActor, ObjectReference akRef) Global
  {"at x,y,z|to target d|to player d" for akRef (target distance from akActor's combat target, -1 with none).}
  Actor target = None
  If akActor
    target = akActor.GetCombatTarget()
  EndIf
  Int toTarget = -1
  If target
    toTarget = akRef.GetDistance(target) as Int
  EndIf
  Return "at " + (akRef.GetPositionX() as Int) + "," + (akRef.GetPositionY() as Int) + "," + (akRef.GetPositionZ() as Int) + "|to target " + toTarget + "|to player " + (akRef.GetDistance(Game.GetPlayer()) as Int)
EndFunction

; fallout4: new
Bool Function InRegion(GlobalVariable akRegion) Global
  {FO3/FNV IsPlayerInRegion: the region's global, which F3NV_RegionWatch keeps at 1 while the player is inside its polygons; False for a region not watched.
  See: docs/fork/fo4_regions.md#built}
  Return akRegion && akRegion.GetValue() != 0.0
EndFunction

; fallout4: new
Function Greeted(ObjectReference akSpeaker) Global
  {An FO3/FNV GREETING line beginning: its speaker has now talked to the player (helper actor value TalkedToPC, which converted GetTalkedToPC conditions read). Fallout 4's own flag is already set by the silent line opening the talk.
  See: docs/fork/fo4_pipeline.md#talked-to-pc}
  Actor a = akSpeaker as Actor
  If a && a.GetValue(AV("talkedtopc")) == 0.0
    a.SetValue(AV("talkedtopc"), 1.0)
  EndIf
EndFunction

; fallout4: new
Function SleepHours(Int aiHours) Global
  {FO3/FNV SetPCSleepHours: the player sleeps aiHours where they stand. Time, AI and effects run on for them, then a bed's healing, which Survival switches off. 0, which cuts a rest short in the source, does nothing.
  See: docs/fork/script_markers.md#setpcsleephours}
  If aiHours > 0
    Game.PassTime(aiHours)
    Game.GetPlayer().ResetHealthAndLimbs()
  EndIf
EndFunction

; fallout4: new
Function TraceTopicInfo(TopicInfo akInfo, ObjectReference akSpeaker) Global
  {A line with no converted script beginning: a player's menu choice (its prompt INFO), a pad, or the Tab exit line; the INFO, its speaker and the speaker's current scene.
  See: docs/fork/fo4_pipeline.md#dialogue-trace}
  If Tracing()
    Actor a = akSpeaker as Actor
    String playing = ""
    If a
      playing = "|scene " + a.GetCurrentScene()
    EndIf
    TraceWrite("choice", akInfo + "|" + TraceName(akSpeaker) + playing)
  EndIf
EndFunction

; fallout4: new
Function TraceScene(Scene akScene, String asWhen) Global
  {A dialogue scene beginning, ending, or one of its phases starting or completing (asWhen: begin, end, phase N start, phase N done).
  See: docs/fork/fo4_pipeline.md#dialogue-trace}
  If Tracing()
    TraceWrite("scenestep", akScene + "|" + asWhen)
  EndIf
EndFunction

; fallout4: new
Function TraceSay(ObjectReference akSpeaker, Topic akTopic, String asWhat) Global
  {A converted Say/SayTo: asked, started, not started (no line began in 2 s) or dropped (one already pending).}
  If Tracing()
    TraceWrite("say", TraceName(akSpeaker) + "|" + akTopic + "|" + asWhat)
  EndIf
EndFunction

; fallout4: new
Bool Function PackageEndRepeats(Package akPackage, Actor akActor, Actor[] akEnded, Float[] afEndedAt) Global
  {A package end fragment run again for akActor while it stays on akPackage: within 1 s, or after it already ended once while a scene now holds akActor. FO4 ends a finished package again on every AI update while it stays current (Continue if PC near), and again when a scene (a talk) takes the actor; FNV ended it once. Stamps akActor's time in the arrays either way. See docs/fork/fo4_pipeline.md#package-end-in-scene}
  Float now = Utility.GetCurrentRealTime()
  F3NV_PackageState packages = PackageState()
  Bool done = packages.Done(akActor)
  packages.Ended(akActor, akPackage)
  Int i = akEnded.Find(akActor)
  If i < 0
    akEnded.Add(akActor)
    afEndedAt.Add(now)
    Return False
  EndIf
  Bool again = akActor.GetCurrentPackage() == akPackage && (now - afEndedAt[i] < 1.0 || (done && akActor.IsInScene()))
  afEndedAt[i] = now
  Return again
EndFunction

; fallout4: new
String Function LimbPart(Int aiLimb) Global
  {Fallout 4's name of FO3/FNV body part aiLimb (GetHitLocation's numbers, 0 Torso to 13 Brain), "" for any other.}
  String[] parts = new String[14]
  parts[0] = "Torso"
  parts[1] = "Head1"
  parts[2] = "Head2"
  parts[3] = "LeftArm1"
  parts[4] = "LeftArm2"
  parts[5] = "RightArm1"
  parts[6] = "RightArm2"
  parts[7] = "LeftLeg1"
  parts[8] = "LeftLeg2"
  parts[9] = "LeftLeg3"
  parts[10] = "RightLeg1"
  parts[11] = "RightLeg2"
  parts[12] = "RightLeg3"
  parts[13] = "Brain"
  If aiLimb < 0 || aiLimb >= 14
    Return ""
  EndIf
  Return parts[aiLimb]
EndFunction

; fallout4: new
Bool Function LimbGone(Actor akActor, Int aiLimb) Global
  {FO3/FNV IsLimbGone: whether akActor's body part aiLimb (LimbPart's numbers) is dismembered.
  See: docs/fork/fo4_pipeline.md#ai-procedure}
  String part = LimbPart(aiLimb)
  Return akActor && part && akActor.IsDismembered(part)
EndFunction

; fallout4: new
Bool Function LimbsGone(Actor akActor, Int aiFirst, Int aiLast) Global
  {FNV IsLimbGone with two numbers: whether any of akActor's body parts aiFirst to aiLast is dismembered.}
  Int limb = aiFirst
  While limb <= aiLast
    If LimbGone(akActor, limb)
      Return True
    EndIf
    limb += 1
  EndWhile
  Return False
EndFunction

; fallout4: new
Function KillLimb(Actor akActor, Actor akKiller, Int aiLimb) Global
  {FO3/FNV KillActor with a limb: akKiller kills akActor, Protected or not, and body part aiLimb bursts, unless it is gone. Never a child's, nor on an actor with no 3D or an essential one.
  See: docs/fork/fo4_pipeline.md#kill-limb}
  If !akActor
    Return
  EndIf
  If akKiller != Game.GetPlayer()
    akActor.SetProtected(False)
  EndIf
  akActor.Kill(akKiller)
  If !LimbGone(akActor, aiLimb) && !akActor.IsChild() && !akActor.IsEssential() && !akActor.IsDisabled() && Has3D(akActor)
    DismemberLimb(akActor, aiLimb, True)
  EndIf
EndFunction

; fallout4: new
Function SetRefEssential(Actor akActor, Bool abEssential) Global
  {FNV SetActorRefEssential. An actor that is down and loses the flag stays down and gets up after, as in FNV: it is Protected until then, for Fallout 4 would stand it up or let it die at once.
  See: docs/fork/fo4_pipeline.md#ghost-people}
  If !abEssential && akActor.IsBleedingOut()
    akActor.SetProtected(True)
    Return
  EndIf
  akActor.SetEssential(abEssential)
  If !abEssential
    akActor.SetProtected(False)
  EndIf
EndFunction

; fallout4: new
Int Function ActorUp(Actor akActor) Global
  {FO3/FNV IsAnimPlaying with no group on an actor: 1 while it is on its feet, 0 while down or dead.
  See: docs/fork/fo4_pipeline.md#ghost-people}
  Return (akActor && !akActor.IsDead() && !akActor.IsBleedingOut()) as Int
EndFunction

; fallout4: new
Function DismemberLimb(Actor akActor, Int aiLimb, Bool abExplode) Global
  {JIP DismemberLimb: take akActor's body part aiLimb (LimbPart's numbers) off, or blow it up.
  See: docs/fork/nvse_script_language.md#small-commands}
  String part = LimbPart(aiLimb)
  If akActor && part
    akActor.Dismember(part, abExplode, !abExplode)
  EndIf
EndFunction

; fallout4: new
Bool Function InCombatWith(Actor akActor, ObjectReference akTarget) Global
  {JIP IsInCombatWith: whether akTarget is one of akActor's combat targets.
  See: docs/fork/nvse_script_language.md#small-commands}
  Actor target = akTarget as Actor
  Return akActor && target && akActor.GetAllCombatTargets().Find(target) >= 0
EndFunction

; fallout4: new
Function SetCellImageSpace(Cell akCell, String asImageSpace) Global
  {FO3/FNV SetCellImageSpace: akCell's colors and light curve become those of the image space with that name.
  See: docs/fork/fo4_pipeline.md#place-commands}
  If akCell
    F3NV_Extender.SetCellImageSpace(akCell, asImageSpace)
  EndIf
EndFunction

; fallout4: new
Function SetLastExteriorDoor(ObjectReference akDoor) Global
  {FO3 SetLastExtDoorActivated: the world map shows the player at akDoor while they are inside. On its own thread, as the script may move the player in only after this line.
  See: docs/fork/fo4_pipeline.md#place-commands}
  Var[] args = new Var[1]
  args[0] = akDoor
  Utility.CallGlobalFunctionNoWait("TES4Polyfill", "MarkExteriorDoor", args)
EndFunction

; fallout4: new
Function MarkExteriorDoor(ObjectReference akDoor) Global
  {SetLastExteriorDoor's thread: waits up to 30 s for the player to be inside, since going in sets the place.}
  Actor player = Game.GetPlayer()
  Int waits = 120
  While waits > 0 && !player.IsInInterior()
    Utility.Wait(0.25)
    waits -= 1
  EndWhile
  If player.IsInInterior()
    F3NV_Extender.SetLastExteriorDoor(akDoor)
  EndIf
EndFunction

; fallout4: new
Function SetZoneRespawns(EncounterZone akZone, Bool abRespawns) Global
  {FO3/FNV SetZoneRespawns: false keeps what was cleared in akZone cleared.
  See: docs/fork/fo4_pipeline.md#place-commands}
  If akZone
    F3NV_Extender.SetZoneRespawns(akZone, abRespawns)
  EndIf
EndFunction

; fallout4: new
Function SetCellName(Cell akCell, Form akNamed) Global
  {FO3/FNV SetCellFullName: akCell takes the title of the message akNamed.
  See: docs/fork/fo4_pipeline.md#place-commands}
  If akCell && akNamed
    F3NV_Extender.SetCellName(akCell, akNamed)
  EndIf
EndFunction

; fallout4: new
Function DispelItem(Actor akActor, Form akItem) Global
  {FO3/FNV Dispel of a chem, which DispelSpell cannot take.
  See: docs/fork/fo4_pipeline.md#place-commands}
  If akActor && akItem
    F3NV_Extender.DispelItem(akActor, akItem)
  EndIf
EndFunction

; fallout4: new
Function ShowSleepWaitMenu(Bool abSleep) Global
  {FNV ShowSleepWaitMenu: the sleep menu, or the wait menu, wherever the player stands.
  See: docs/fork/fo4_pipeline.md#place-commands}
  F3NV_Extender.ShowSleepWaitMenu(abSleep)
EndFunction

; fallout4: new
Function SetMerchantChest(ObjectReference akVendor, ObjectReference akChest) Global
  {FO3/FNV SetMerchantContainer: akVendor sells from akChest from now on. Nothing without F3NV.dll.
  See: docs/fork/fo4_pipeline.md#merchant-chests}
  Actor vendor = akVendor as Actor
  If vendor && akChest
    F3NV_Extender.SetMerchantChest(vendor, akChest)
  EndIf
EndFunction

; fallout4: new
Float Function EngineCheck(ObjectReference akRef, String asCheck, Form akForm = None, Int aiValue = 0) Global
  {What Fallout 4's condition function asCheck answers about akRef, which Papyrus has no call for; 0 without F3NV.dll.
  See: docs/fork/fo4_pipeline.md#engine-checks}
  Return EngineAnswer(akRef, asCheck, akForm, aiValue, 0.0)
EndFunction

; fallout4: new
Float Function EngineAnswer(ObjectReference akRef, String asCheck, Form akForm, Int aiValue, Float afWithout) Global
  {EngineCheck's answer, or afWithout when F3NV.dll cannot ask.
  See: docs/fork/fo4_pipeline.md#engine-checks}
  Float[] answer = F3NV_Extender.Ask(asCheck, akRef, akForm, aiValue)
  If answer && answer.Length > 0
    Return answer[0]
  EndIf
  Return afWithout
EndFunction

; fallout4: new
Float Function BaseStat(Actor akActor, String asStat) Global
  {FO3/FNV GetBaseActorValue on a S.P.E.C.I.A.L. stat: as it was picked, before perks, implants, clothes and chems.
  See: docs/fork/fo4_pipeline.md#permanent-stats}
  Return akActor.GetBaseValue(TES4Polyfill.AV(asStat))
EndFunction

; fallout4: new
Float Function PermanentStat(Actor akActor, String asStat) Global
  {FO3/FNV GetPermanentActorValue on a S.P.E.C.I.A.L. stat: without clothes, chems and the like. All in without F3NV.dll.
  See: docs/fork/fo4_pipeline.md#permanent-stats}
  ActorValue stat = TES4Polyfill.AV(asStat)
  Return EngineAnswer(akActor, "GetPermanentValue", stat, 0, akActor.GetValue(stat))
EndFunction

; fallout4: new
Bool Function InZone(ObjectReference akRef, EncounterZone akZone) Global
  {FO3/FNV GetInZone: whether akZone is the encounter zone of akRef's cell, or else of its worldspace. Without F3NV.dll
  Papyrus's own zone answers, which a zone set on akRef itself comes before.
  See: docs/fork/fo4_pipeline.md#engine-checks}
  Bool papyrusZone = akRef && akRef.GetEncounterZone() == akZone
  Return EngineAnswer(akRef, "GetInZone", akZone, 0, papyrusZone as Float) != 0.0
EndFunction

; fallout4: new
Bool Function InCritStage(Actor akActor, Int aiStage) Global
  {FO3/FNV IsInCriticalStage: whether akActor's critical death is at aiStage (0 none, 1 and 2 goo, 3 and 4 ash). Without
  F3NV.dll it is at none.}
  Float[] answer = F3NV_Extender.Ask("IsInCriticalStage", akActor, None, aiStage)
  If answer && answer.Length > 0
    Return answer[0] != 0.0
  EndIf
  Return aiStage == 0
EndFunction

; fallout4: new
Int Function HitPart(ObjectReference akRef, String asCheck) Global
  {The body part asCheck (GetHitLocation, GetKillingBlowLimb) names for akRef, by FO3/FNV's number (LimbPart's); -1 none.
  Fallout 4 has three more parts of the head, 2 to 4.}
  Int part = EngineCheck(akRef, asCheck) as Int
  If part >= 5
    Return part - 3
  ElseIf part > 1
    Return 1
  EndIf
  Return part
EndFunction

; fallout4: new
Float Function Distance2D(ObjectReference akRef, ObjectReference akOther) Global
  {JIP GetDistance2D: the distance between two references with their height left out.
  See: docs/fork/nvse_script_language.md#small-commands}
  Float x = akRef.X - akOther.X
  Float y = akRef.Y - akOther.Y
  Return Math.Sqrt(x * x + y * y)
EndFunction

; fallout4: new
F3NV_PackageState Function PackageState() Global
  {The helper plugin's package state quest (F3NV_PackageState).}
  Return Game.GetFormFromFile(0x902, "FalloutHelpers.esl") as F3NV_PackageState
EndFunction

; fallout4: new
Int Function AIProcedure(Actor akActor) Global
  {FO3/FNV GetCurrentAIProcedure, as far as Fallout 4 can tell: 17 (Done) while the package whose end fragment last ran is still akActor's current one, 8 (Sleep) while asleep, 21 (Get Up) while getting out of a seat, else -1.
  See: docs/fork/fo4_pipeline.md#ai-procedure}
  If !akActor
    Return -1
  ElseIf PackageState().Done(akActor)
    Return 17
  ElseIf akActor.GetSleepState() >= 3
    Return 8
  ElseIf akActor.GetSitState() == 4
    Return 21
  EndIf
  Return -1
EndFunction

; fallout4: new
F3NV_State Function SourceState() Global
  {The helper plugin's remembered source-game state quest (F3NV_State).}
  Return Game.GetFormFromFile(0x903, "FalloutHelpers.esl") as F3NV_State
EndFunction

; fallout4: new
Function AnimPlayed(ObjectReference akRef, String asGroup, Float afSeconds) Global
  {FO3/FNV PlayGroup on a reference another script's IsAnimPlaying reads, or on a region imposter: remembered for AnimPlaying and ResumeAnim.
  See: docs/fork/fo4_plan_closing_drift.md#g16}
  SourceState().AnimPlayed(akRef, asGroup, Utility.GetCurrentRealTime(), afSeconds)
EndFunction

; fallout4: new
Bool Function Has3D(ObjectReference akRef) Global
  {akRef has 3D, waiting out a load under way. WaitFor3DLoad never returns for an object that has nothing to load.
  See: docs/fork/fo4_pipeline.md#unloaded-sound}
  If !akRef || akRef.Is3DLoaded()
    Return akRef as Bool
  EndIf
  Return (akRef as Actor || akRef.GetBaseObject().GetWorldModelPath() != "") && akRef.WaitFor3DLoad()
EndFunction

; fallout4: new
Function ResumeAnim(ObjectReference akRef) Global
  {A region imposter just enabled (F3NV_ImposterGate) plays the animation a script last started on it (AnimPlayed), if it still runs.
  See: docs/fork/fo4_pipeline.md#imposter-plays}
  String running = SourceState().AnimRunning(akRef, Utility.GetCurrentRealTime())
  If running != "" && Has3D(akRef)
    akRef.PlayGamebryoAnimation(running, True)
  EndIf
EndFunction

; fallout4: new
Int Function AnimPlaying(ObjectReference akRef, String asGroup) Global
  {FO3/FNV IsAnimPlaying of an animation any script plays (AnimPlayed): 1 while asGroup ("" any) runs on akRef with its 3D loaded, or while a door nothing played opens or closes.}
  If !akRef || !akRef.Is3DLoaded()
    Return 0
  EndIf
  Int playing = SourceState().AnimPlaying(akRef, asGroup, Utility.GetCurrentRealTime())
  If playing >= 0
    Return playing
  EndIf
  Int opening = 0
  If akRef.GetBaseObject() as Door
    opening = akRef.GetOpenState()
  EndIf
  Return (opening == 2 || opening == 4) as Int
EndFunction

; fallout4: new
Int Function AnimAction(ObjectReference akRef) Global
  {FO3/FNV GetAnimAction besides attacks: 13 while an idle a script played (AnimPlayed) runs on akRef, 7 while it blocks, else -1.
  See: docs/fork/script_markers.md#getanimaction}
  If !akRef || !akRef.Is3DLoaded()
    Return -1
  ElseIf SourceState().AnimPlaying(akRef, "PlayIdle", Utility.GetCurrentRealTime()) == 1
    Return 13
  ElseIf akRef.GetAnimationVariableBool("IsBlocking")
    Return 7
  EndIf
  Return -1
EndFunction

; fallout4: new
Function SetPackDuration(Actor akActor, Float afMinutes) Global
  {FO3/FNV SetPackDuration: akActor's current package ends afMinutes of game time from now, when it chooses a package again (F3NV_State.TimePackage).
  See: docs/fork/fo4_plan_closing_drift.md#g16}
  If akActor
    SourceState().TimePackage(akActor, akActor.GetCurrentPackage(), Utility.GetCurrentGameTime() + afMinutes / 1440.0)
  EndIf
EndFunction

; fallout4: new
Function StartCannibal(Actor akEater, ObjectReference akCorpse) Global
  {FO3/FNV StartCannibal: akEater feeds on akCorpse, remembered for HasBeenEaten when akEater is the player.}
  If akEater && akCorpse as Actor
    akEater.StartCannibal(akCorpse as Actor)
    If akEater == Game.GetPlayer()
      SourceState().Ate(akCorpse)
    EndIf
  EndIf
EndFunction

; fallout4: new
Function StartMisterSandman(Actor akKiller, ObjectReference akSleeper) Global
  {FO3/FNV StartMisterSandman: akKiller kills akSleeper in its sleep, as Fallout4.esm's own Mister Sandman perk does
  (PRKF_MisterSandman_0004B258: the feed animation, then the kill). See docs/fork/fo4_perks.md#activate}
  Actor sleeper = akSleeper as Actor
  If akKiller && sleeper
    akKiller.StartVampireFeed(sleeper)
    Utility.Wait(3.0)
    sleeper.Kill(akKiller)
  EndIf
EndFunction

; fallout4: new
Bool Function HasBeenEaten(ObjectReference akCorpse) Global
  {FO3/FNV HasBeenEaten: whether the player ate akCorpse (StartCannibal).}
  Return akCorpse && SourceState().WasEaten(akCorpse)
EndFunction

; fallout4: new
Bool Function InTalk(Actor akActor) Global
  {FO3/FNV GetCurrentAIPackage 6, the package an actor runs while it talks: akActor is in a scene, or is the dialogue gate's speaker and the talk goes on.
  See: docs/fork/fo4_plan_closing_drift.md#g17}
  Return akActor && (akActor.IsInScene() || TalksWithPlayer(akActor))
EndFunction

; fallout4: new
Bool Function TalksWithPlayer(ObjectReference akSpeaker) Global
  {Whether akSpeaker is the dialogue gate's speaker (F3NV_State.Talker) and its talk with the player goes on.}
  Return akSpeaker && SourceState().Talker == akSpeaker && PlayerIsInDialogue()
EndFunction

; fallout4: new
Bool Function IsTalking(ObjectReference akSpeaker) Global
  {FO3/FNV IsTalking: a line of akSpeaker plays, to anyone, or it talks with the player. Fallout 4's IsInDialogueWithPlayer leaves out a line said on its own. See docs/fork/fo4_pipeline.md#is-talking}
  Actor speaker = akSpeaker as Actor
  Return speaker && speaker.IsTalking() || TalksWithPlayer(akSpeaker)
EndFunction

; fallout4: new
Function PlayMusic(MusicType akMusic) Global
  {FO3/FNV PlayMusic: akMusic once over the cell's music; nothing for a music type with no file (1NoMusic).
  See: docs/fork/fo4_plan_closing_drift.md#g17}
  If akMusic
    akMusic.Add()
  EndIf
EndFunction

; fallout4: new
Function ResetInventory(ObjectReference akRef) Global
  {FO3/FNV ResetInventory of a container: the engine's Reset, at most once per game hour as scripts call it every pass. An actor keeps its inventory, as Reset moves and revives it.
  See: docs/fork/fo4_plan_closing_drift.md#g17}
  If akRef && akRef.GetBaseObject() as Container && SourceState().ResetDue(akRef, Utility.GetCurrentGameTime())
    akRef.Reset()
  EndIf
EndFunction

; fallout4: new
Function IgnoreCrime(Actor akActor, Bool abIgnore) Global
  {FO3/FNV IgnoreCrime: akActor stops (abIgnore) or resumes reporting the player's crimes, through its crime faction.
  See: docs/fork/fo4_plan_script_functions.md#ignore-crime}
  If akActor
    SourceState().IgnoreCrime(akActor, abIgnore)
  EndIf
EndFunction

; fallout4: new
Int Function GetIgnoreCrime(Actor akActor) Global
  {FO3/FNV GetIgnoreCrime: 1 while akActor ignores crime (IgnoreCrime), else 0.}
  If akActor && SourceState().IgnoresCrime(akActor)
    Return 1
  EndIf
  Return 0
EndFunction

; fallout4: new
Function SetInCharGen(Bool abInCharGen) Global
  {FO3/FNV SetInCharGen, remembered for GetInCharGen; Fallout 4's own state, which only holds saving and waiting, stays off.
  See: docs/fork/fo4_plan_script_functions.md#ignore-crime}
  SourceState().InCharGen = abInCharGen
  Game.SetInCharGen(False, False, False)
EndFunction

; fallout4: new
Int Function GetInCharGen() Global
  {FO3/FNV GetInCharGen: 1 between SetInCharGen 1 and SetInCharGen 0, else 0.}
  If SourceState().InCharGen
    Return 1
  EndIf
  Return 0
EndFunction

; fallout4: new
Function TracePackage(Actor akActor, String asFragment) Global
  {A converted package section running (its PF_ script's fragment): the actor and the fragment.}
  If Tracing()
    TraceWrite("package", TraceName(akActor) + "|" + asFragment + "|" + akActor.GetCurrentPackage())
  EndIf
EndFunction

; fallout4: new
Function TraceLoad(ObjectReference akRef) Global
  {A scripted actor's 3D loading: where it is now, and (TraceLoadLater) 5 s later, to tell a fall from a placement.}
  If Tracing()
    TraceWrite("load", TracePosition(akRef, "loaded"))
    Var[] args = new Var[1]
    args[0] = akRef
    Utility.CallGlobalFunctionNoWait("TES4Polyfill", "TraceLoadLater", args)
  EndIf
EndFunction

; fallout4: new
Function TraceLoadLater(ObjectReference akRef) Global
  {TraceLoad's second sample, 5 s after the load.}
  Utility.Wait(5.0)
  TraceWrite("load", TracePosition(akRef, "5 s later"))
EndFunction

; fallout4: new
String Function TracePosition(ObjectReference akRef, String asWhen) Global
  {A trace line's reference, x, y, z and moment.}
  Return TraceName(akRef) + "|" + akRef.GetPositionX() + "|" + akRef.GetPositionY() + "|" + akRef.GetPositionZ() + "|" + asWhen
EndFunction

; fallout4: new
Function TraceActivate(ObjectReference akRef, ObjectReference akActionRef) Global
  {A scripted actor's OnActivate: who activated it.}
  If Tracing()
    TraceWrite("activate", TraceName(akRef) + "|" + TraceName(akActionRef))
  EndIf
EndFunction

; fallout4: new
Function TraceTrigger(ObjectReference akRef, ObjectReference akActionRef) Global
  {A scripted trigger's OnTriggerEnter: who entered, and how many references it holds.}
  If Tracing()
    TraceWrite("trigger", TraceName(akRef) + "|entered by " + TraceName(akActionRef) + "|inside " + akRef.GetTriggerObjectCount())
  EndIf
EndFunction

; fallout4: new
Function TraceTriggerAttach(ObjectReference akRef) Global
  {A scripted trigger's cell attaching: how many references it holds and the player's distance, now and (TraceTriggerLater) 3 s later.}
  If Tracing()
    TraceWrite("trigger", TraceTriggerCount(akRef, "attached"))
    Var[] args = new Var[1]
    args[0] = akRef
    Utility.CallGlobalFunctionNoWait("TES4Polyfill", "TraceTriggerLater", args)
  EndIf
EndFunction

; fallout4: new
Function TraceTriggerLater(ObjectReference akRef) Global
  {TraceTriggerAttach's second sample, 3 s after the attach.}
  Utility.Wait(3.0)
  TraceWrite("trigger", TraceTriggerCount(akRef, "3 s later"))
EndFunction

; fallout4: new
String Function TraceTriggerCount(ObjectReference akRef, String asWhen) Global
  {A trace line's trigger, the references inside it, the player's distance and moment.}
  Return TraceName(akRef) + "|" + asWhen + "|inside " + akRef.GetTriggerObjectCount() + "|player at " + Game.GetPlayer().GetDistance(akRef)
EndFunction

; fallout4: new
Function TraceAnimEvents(ScriptObject akListener, ObjectReference akRef) Global
  {While tracing, `akListener` hears `akRef`'s combat graph events (TraceAnim): attack, ready and fire, and what cuts a swing short (hit reaction, stagger, block, recoil).}
  If !Tracing()
    Return
  EndIf
  String[] names = new String[34]
  names[18] = "preHitFrame"
  names[19] = "weaponSwing"
  names[20] = "attackWinStart"
  names[21] = "attackWinEnd"
  names[22] = "hitReactionStart"
  names[23] = "hitReactionStop"
  names[24] = "staggerStart"
  names[25] = "staggerStop"
  names[26] = "staggerExit"
  names[27] = "blockStart"
  names[28] = "blockStop"
  names[29] = "recoil"
  names[30] = "recoilStop"
  names[31] = "recoilExit"
  names[32] = "meleeattackStart"
  names[33] = "attackRelease"
  names[0] = "rangedAttackStart"
  names[1] = "weaponFire"
  names[2] = "AttackState0"
  names[3] = "attackState"
  names[4] = "ReadyState"
  names[5] = "AttackEnd"
  names[6] = "attackStop"
  names[7] = "weaponDraw"
  names[8] = "HitFrame"
  names[9] = "weaponSheathe"
  names[10] = "attackStart"
  names[11] = "AttackState1"
  names[12] = "AttackState2"
  names[13] = "AttackState3"
  names[14] = "AttackState4"
  names[15] = "reloadComplete"
  names[16] = "reloadEnd"
  names[17] = "initiateStart"
  Int i = 0
  While i < names.Length
    akListener.RegisterForAnimationEvent(akRef, names[i])
    i += 1
  EndWhile
  TraceEquipped(akRef as Actor)
EndFunction

; fallout4: new
Function TraceEquipped(Actor akActor) Global
  {While tracing, `akActor`'s equipped weapon in each of equip indices 0-4 (a robot's slots in its race's QNAM order).}
  If !Tracing() || !akActor
    Return
  EndIf
  String found = ""
  Int slot = 0
  While slot < 5
    found += "|" + akActor.GetEquippedWeapon(slot)
    slot += 1
  EndWhile
  TraceWrite("equipped", TraceName(akActor) + found)
EndFunction

; fallout4: new
Function TraceAnim(ObjectReference akSource, String asEventName) Global
  {One graph event TraceAnimEvents registered for; an attack start, swing or stop adds the combat target, distance and heading angle.}
  If !Tracing()
    Return
  EndIf
  String aim = ""
  Actor target = None
  If akSource as Actor
    target = (akSource as Actor).GetCombatTarget()
  EndIf
  If target && (asEventName == "initiateStart" || asEventName == "weaponSwing" || asEventName == "attackStop")
    aim = "|target " + TraceName(target) + "|dist " + (akSource.GetDistance(target) as Int) + "|angle " + (akSource.GetHeadingAngle(target) as Int)
  EndIf
  TraceWrite("anim", TraceName(akSource) + "|" + asEventName + aim)
EndFunction

; fallout4: new
Function TracePackageStart(ObjectReference akActor, Package akPackage) Global
  {A scripted actor starting a package (OnPackageStart).}
  If Tracing()
    TraceWrite("pkgstart", TraceName(akActor) + "|" + akPackage)
  EndIf
EndFunction

; fallout4: new
Function TraceHit(ObjectReference akTarget, ObjectReference akAggressor, Form akSource) Global
  {A scripted reference's OnHit: who was hit, by whom, with what, and the target's health after the hit over its base (actors).}
  If Tracing()
    Actor target = akTarget as Actor
    String health = ""
    If target
      health = "" + target.GetValue(AV("Health")) + "/" + target.GetBaseValue(AV("Health"))
    EndIf
    TraceWrite("hit", TraceName(akTarget) + "|" + TraceName(akAggressor) + "|" + akSource + "|" + health)
  EndIf
EndFunction

; fallout4: new
Function KeepAlive(Actor akActor, ObjectReference akAggressor, bool abKept) Global
  {The end of an OnHit that can reset its actor's health (abKept: it did this hit). The actor is Protected so a lethal hit can't land before a reset. A hit the script reset keeps it Protected; any other drops it, so the next killing hit kills, as in FNV (a Protected creature's killing hit refills it instead). A hit that left it at no health kills it now. See docs/fork/fo4_pipeline.md#hit-proof}
  If !akActor || akActor.IsDead()
    Return
  EndIf
  akActor.SetProtected(abKept)
  If !abKept && akActor.GetValue(AV("Health")) <= 0.0
    If Tracing()
      TraceWrite("hit", TraceName(akActor) + "|" + TraceName(akAggressor) + "|not kept alive")
    EndIf
    akActor.Kill(akAggressor as Actor)
  EndIf
EndFunction

; fallout4: new
Function TraceDeath(ObjectReference akDead, Actor akKiller) Global
  {A scripted actor's OnDeath: who died and who killed them.}
  If Tracing()
    TraceWrite("death", TraceName(akDead) + "|" + TraceName(akKiller))
  EndIf
EndFunction

; fallout4: new
Function SwapMaterial(ObjectReference akRef, MatSwap akSwap) Global
  {FNV SwapTexture: akSwap becomes the reference's persistent material swap (F4SE), which the game applies whenever its 3D loads; a shown reference is reloaded at once. F4SE's ApplyMaterialSwap changed the material without redrawing it.}
  If !akRef || !akSwap
    Return
  EndIf
  akRef.SetMaterialSwap(akSwap)
  If !akRef.IsDisabled()
    akRef.Disable()
    akRef.Enable()
  EndIf
EndFunction

; fallout4: new
Int Function LockState(ObjectReference akRef) Global
  {FO3/FNV GetLocked: 0 unlocked, 1 locked, 2 a lock that is broken, or a terminal that locked the player out (F3NV.dll counts that as broken) or that no skill opens.
  See: docs/fork/fo4_pipeline.md#getlocked-states}
  If !akRef || !akRef.IsLocked()
    Return 0
  ElseIf akRef.IsLockBroken() || (akRef.GetLockLevel() > 100 && akRef.GetBaseObject() is Terminal)
    Return 2
  EndIf
  Return 1
EndFunction

; fallout4: replaces SetDestroyed f6bdab428e21960a27fdcf1a055b2e7cf85edc33
Function SetDestroyed(ObjectReference akRef, FormList akDestroyed, Bool abDestroyed = True) Global
  {FO3/FNV SetDestroyed: FO4's destroyed state and the destroyed list GetDestroyed reads. FNV's destroyed door cannot be used, by the player or by NPCs' paths; FO4's still opens, so a destroyed unlocked door is also locked Inaccessible, and a door locked that way unlocks when it is no longer destroyed. A talker in a talk is destroyed once that is over (DestroyAfterTalk).
  See: docs/fork/fo4_pipeline.md#destroyed-doors}
  If akRef == None
    Return
  EndIf
  If abDestroyed && !(akRef as Actor) && InConversation(akRef, None)
    Var[] args = new Var[2]
    args[0] = akRef
    args[1] = akDestroyed
    Utility.CallGlobalFunctionNoWait("TES4Polyfill", "DestroyAfterTalk", args)
  Else
    akRef.SetDestroyed(abDestroyed)
  EndIf
  If akRef.GetBaseObject() as Door
    If abDestroyed && !akRef.IsLocked()
      akRef.SetLockLevel(254)
      akRef.Lock(true)
    ElseIf !abDestroyed && akRef.IsLocked() && akRef.GetLockLevel() == 254
      akRef.Lock(false)
    EndIf
  EndIf
  If akDestroyed == None
    Return
  EndIf
  If abDestroyed
    If !akDestroyed.HasForm(akRef)
      akDestroyed.AddForm(akRef)
    EndIf
  Else
    While akDestroyed.HasForm(akRef)
      akDestroyed.RemoveAddedForm(akRef)
    EndWhile
  EndIf
EndFunction

; fallout4: new
Function DestroyAfterTalk(ObjectReference akRef, FormList akDestroyed) Global
  {SetDestroyed on a talking activator in the middle of a talk: FO3/FNV let it finish, but FO4 takes a destroyed object for dead and a dead speaker's scene ends at once. So it is destroyed when it has been out of the talk for a second (10 minutes at most), unless something took it off akDestroyed meanwhile.
  See: docs/fork/fo4_pipeline.md#destroyed-talkers}
  Int waited = 0
  Int quiet = 0
  While quiet < 2 && waited < 1200
    Utility.Wait(0.5)
    waited += 1
    quiet += 1
    If InConversation(akRef, None)
      quiet = 0
    EndIf
  EndWhile
  If akDestroyed == None || akDestroyed.HasForm(akRef)
    akRef.SetDestroyed(True)
  EndIf
  If Tracing()
    TraceWrite("destroyed", TraceName(akRef) + "|after its talk|" + (waited * 0.5) + " s|" + akRef.IsDestroyed())
  EndIf
EndFunction

; fallout4: new
Function Alert(ObjectReference akActor, Bool abAlerted) Global
  {FO3/FNV SetAlert: the alerted state with the weapon out. FO4's SetAlert keeps a drawn weapon out but draws none, so alerting also draws it; clearing only clears, and the AI holsters it.
  See: docs/fork/fo4_pipeline.md#set-alert}
  Actor a = akActor as Actor
  If !a
    Return
  EndIf
  a.SetAlert(abAlerted)
  If abAlerted
    SetWeaponOut(a, True)
  EndIf
  If Tracing()
    TraceWrite("alert", TraceName(a) + "|" + abAlerted + "|drawn " + a.IsWeaponDrawn())
  EndIf
EndFunction

; fallout4: new
Function Restrain(ObjectReference akActor, Bool abRestrained) Global
  {FO3/FNV SetRestrained: FO4's, then, when the state changed, the actor re-evaluates its packages, which FO4 does not do by itself (vanilla frees a captive with SetRestrained(false), then EvaluatePackage); a GameMode block repeating it changes nothing. Traced with whether the state changed, the package chosen and the sit state.
  See: docs/fork/fo4_pipeline.md#restrained}
  Actor a = akActor as Actor
  If !a
    Return
  EndIf
  Bool changed = a.SetRestrained(abRestrained)
  If changed
    a.EvaluatePackage()
  EndIf
  If changed && Tracing()
    TraceWrite("restrained", TraceName(a) + "|" + abRestrained + "|changed " + changed + "|" + a.GetCurrentPackage() + "|sit " + a.GetSitState())
  EndIf
EndFunction

; fallout4: new
Function SetSex(ObjectReference akActor, String asSex) Global
  {FO3/FNV SexChange [0/1]: FO4 Papyrus has no sex setter, so the F3NV plugin runs the game's SexChange, which toggles; only when the sex differs. male/0, female/1, else toggle.}
  Actor a = akActor as Actor
  If !a
    Return
  EndIf
  Int target = -1
  If asSex == "male" || asSex == "0"
    target = 0
  ElseIf asSex == "female" || asSex == "1"
    target = 1
  EndIf
  If target < 0 || a.GetLeveledActorBase().GetSex() != target
    CRUI_Sex.ChangeSex(a)
  EndIf
EndFunction

; fallout4: new
Function AgeRace(ObjectReference akActor, Int aiSteps) Global
  {FO3 AgeRace: the actor one race younger (aiSteps < 0) or older (> 0) along Fallout 4's one pair, HumanRace and FalloutHelpers.esl's F3NV_PlayerChildRace (0xD00); any other race stays. Fallout 4 leaves a race's height off the player, so the player also takes the child race's (HumanChildRace DATA, 0.825) by SetScale, and 1 back. See docs/fork/fo4_fo3_child_player.md#child-height}
  Actor a = akActor as Actor
  Race human = Game.GetFormFromFile(0x13746, "Fallout4.esm") as Race
  Race child = Game.GetFormFromFile(0xD00, "FalloutHelpers.esl") as Race
  If !a || !child
    Return
  EndIf
  Race now = a.GetRace()
  Bool player = a == Game.GetPlayer()
  If aiSteps < 0 && now == human
    a.SetRace(child)
    If player
      a.SetScale(0.825)
    EndIf
  ElseIf aiSteps > 0 && now == child
    a.SetRace(human)
    If player
      a.SetScale(1.0)
    EndIf
  EndIf
  If Tracing()
    TraceWrite("agerace", TraceName(a) + "|" + aiSteps + "|" + now + "|" + a.GetRace())
  EndIf
EndFunction

; fallout4: new
Function ChangeFatigue(Actor akActor, ActorValue akFatigue, Int aiOp, Float afValue) Global
  {FO3/FNV Fatigue, a helper actor value on Fallout 4: aiOp 0 sets its base (SetAV), 1 mods it, 2 damages it, 3 restores it, 4 forces its current value, base kept (ForceAV: the thugs' get-up trick, ForceAV -1 under a base of 280). At 0 or below the actor is knocked out and recovers 1 a second (fFatigueReturnBase) toward its base, as FO3/FNV's engine does; above 0 it wakes. See docs/fork/fo4_pipeline.md#fatigue}
  If !akActor || !akFatigue || akActor.IsDead()
    Return
  EndIf
  If aiOp == 0
    akActor.SetValue(akFatigue, afValue)
  ElseIf aiOp == 1
    akActor.ModValue(akFatigue, afValue)
  ElseIf aiOp == 2
    akActor.DamageValue(akFatigue, afValue)
  ElseIf aiOp == 3
    akActor.RestoreValue(akFatigue, afValue)
  ElseIf afValue < akActor.GetValue(akFatigue)
    akActor.DamageValue(akFatigue, akActor.GetValue(akFatigue) - afValue)
  Else
    akActor.RestoreValue(akFatigue, afValue - akActor.GetValue(akFatigue))
  EndIf
  If akActor.GetValue(akFatigue) > 0.0
    If akActor.IsUnconscious()
      akActor.SetUnconscious(False)
    EndIf
  ElseIf !akActor.IsUnconscious()
    akActor.SetUnconscious(True)
    Var[] args = new Var[2]
    args[0] = akActor
    args[1] = akFatigue
    Utility.CallGlobalFunctionNoWait("TES4Polyfill", "RecoverFatigue", args)
  EndIf
EndFunction

; fallout4: replaces GetIsCreature 16dd36686d4329c258758ec7ad2f645bac82d363
Bool Function GetIsCreature(Actor akActor) Global
  {FO3/FNV GetIsCreature: whether akActor is a creature, not a person. Fallout 4 marks people's races ActorTypeNPC (HumanRace, GhoulRace) and super mutants', NPCs in FO3/FNV, ActorTypeSuperMutant; a creature's race carries neither. See docs/fork/fo4_pipeline.md#script-casts}
  If akActor == None
    Return False
  EndIf
  Keyword npc = Game.GetFormFromFile(0x13794, "Fallout4.esm") as Keyword
  Keyword mutant = Game.GetFormFromFile(0x6D7B6, "Fallout4.esm") as Keyword
  Return !akActor.HasKeyword(npc) && !akActor.HasKeyword(mutant)
EndFunction

; fallout4: new
Int Function GetBroadcastState(ObjectReference akStation) Global
  {FNV GetBroadcastState on a radio station: 1 while its reference is enabled (a disabled transmitter broadcasts nothing), else 0. See docs/fork/fo4_radio.md#broadcast-state}
  If akStation && !akStation.IsDisabled()
    Return 1
  EndIf
  Return 0
EndFunction

; fallout4: new
Function SetBroadcastState(ObjectReference akStation, Bool abOn) Global
  {FNV SetBroadcastState on a radio station: enables its reference to broadcast, disables it to stop. The transmitter has no 3D, so the enable must not wait for it. See docs/fork/fo4_radio.md#broadcast-state}
  If !akStation
    Return
  ElseIf abOn
    akStation.EnableNoWait()
  Else
    akStation.Disable()
  EndIf
EndFunction

; fallout4: new
Function StartRadioConversation(ObjectReference akStation, String asTopic) Global
  {FO3/FNV StartRadioConversation on a radio station: its program (the playlist that named itself on the station) starts at the step whose first topic is asTopic. See docs/fork/fo4_radio.md#start-radio-conversation}
  F3NV_RadioStation station = akStation as F3NV_RadioStation
  If station && station.Playlist
    station.Playlist.StartAt(asTopic)
  Else
    Debug.Trace("TES4Radio|no program|" + akStation + "|" + asTopic)
  EndIf
EndFunction

; fallout4: new
Function SetNPCRadio(Actor akActor, Bool abOn, ObjectReference akStation) Global
  {FO3/FNV SetNPCRadio: akActor plays akStation's program (a receiver placed at the actor), or stops. See docs/fork/fo4_radio.md#npc-radio}
  F3NV_RadioStation station = akStation as F3NV_RadioStation
  If station && station.Playlist
    station.Playlist.SetNPCRadio(akActor, abOn)
  Else
    Debug.Trace("TES4Radio|no program|" + akStation + "|SetNPCRadio")
  EndIf
EndFunction

; fallout4: new
Function SetNightEye(Actor akActor, Float afValue) Global
  {FO3/FNV SetAV NightEye on the player (Cateye, Dead Money's Ghost Sight): Fallout 4 has no Night Eye, so above 0 it plays the Night Person perk's night vision as that perk's effect does (NightPersonperkImodOn, then NightPersonperkImod), and 0 or below ends it (NightPersonperkImodOff). Nothing for another actor. See docs/fork/fo4_pipeline.md#night-eye}
  If akActor != Game.GetPlayer()
    Return
  EndIf
  ImageSpaceModifier intro = Game.GetFormFromFile(0x1E5DC3, "Fallout4.esm") as ImageSpaceModifier
  ImageSpaceModifier vision = Game.GetFormFromFile(0x1D16EA, "Fallout4.esm") as ImageSpaceModifier
  ImageSpaceModifier outro = Game.GetFormFromFile(0x1E5DC2, "Fallout4.esm") as ImageSpaceModifier
  If !intro || !vision || !outro
    Return
  EndIf
  intro.Remove()
  If afValue > 0.0
    vision.Remove()
    outro.Remove()
    intro.Apply(1.0)
    Utility.Wait(0.83)
    intro.PopTo(vision, 1.0)
  Else
    vision.PopTo(outro, 1.0)
  EndIf
EndFunction

; fallout4: new
Function RemoveMe(ObjectReference akItem, ObjectReference akTarget = None) Global
  {FO3/FNV RemoveMe: a scripted item leaves the inventory holding it (into akTarget when given), as vanilla's PAFramePurchaseScript removes itself; one placed in the world is deleted, or moved into akTarget. Delete alone leaves an inventory item in place, so FNV's ammo boxes paid out every pass. See docs/fork/fo4_pipeline.md#remove-me}
  ObjectReference holder = akItem.GetContainer()
  If holder
    holder.RemoveItem(akItem, 1, True, akTarget)
  ElseIf akTarget
    akTarget.AddItem(akItem, 1, True)
  Else
    akItem.Delete()
  EndIf
EndFunction

; fallout4: new
Function UseCarried(Actor akActor, Form akItem) Global
  {A FO3/FNV Use Item At package aimed at a potion the actor carries: one is used up; without any, nothing happens (EquipItem would give one). See docs/fork/fo4_pipeline.md#script-package-item}
  If akActor && akItem && akActor.GetItemCount(akItem) > 0
    akActor.EquipItem(akItem)
  EndIf
EndFunction

; fallout4: new
Int Function PlaceAtReticle(Form akBase, Float afMax) Global
  {FO3/FNV PlaceAtReticle: puts one akBase, facing as the player does, where a shot along the crosshair would end within afMax units (50,000 at most); 1, or 0 when no loaded cell holds that spot. See docs/fork/nvse_script_language.md#crosshair}
  Float[] at = F3NV_Extender.AimPoint(Math.Min(afMax, 50000.0))
  If !akBase || at.Length < 3
    Return 0
  EndIf
  ObjectReference player = Game.GetPlayer()
  ObjectReference made = player.PlaceAtMe(akBase, 1, False, True)
  made.SetPosition(at[0], at[1], at[2])
  made.SetAngle(0.0, 0.0, player.GetAngleZ())
  made.Enable()
  Return 1
EndFunction

; fallout4: new
Function RecoverFatigue(Actor akActor, ActorValue akFatigue) Global
  {A knocked-out actor's Fatigue returning 1 a second until it is above 0, then the actor wakes; while its base is 0 or below (a script's SetAV) it stays down until a script restores or sets it.}
  While akActor && !akActor.IsDead() && akActor.IsUnconscious() && akActor.GetValue(akFatigue) <= 0.0 && akActor.GetBaseValue(akFatigue) > 0.0
    Utility.Wait(1.0)
    akActor.RestoreValue(akFatigue, 1.0)
  EndWhile
  If akActor && !akActor.IsDead() && akActor.IsUnconscious() && akActor.GetValue(akFatigue) > 0.0
    akActor.SetUnconscious(False)
  EndIf
EndFunction

; fallout4: new
Bool Function SpeakerFree(Scene akScene, ObjectReference akSpeaker, Float afPatience = 60.0) Global
  {Whether akSpeaker may take alias 0 (Speaker) of akScene's quest: while another actor holding it is in a playing scene of that quest other than akScene (its conversation still going: a split line's next part, a menu, an answer), waits up to afPatience seconds, as FO3/FNV hold a greeting until the player's conversation ends; False when it does not end by then. See docs/fork/fo4_pipeline.md#greeting-waits}
  ReferenceAlias speaker = akScene.GetOwningQuest().GetAlias(0) as ReferenceAlias
  Float waited = 0.0
  Bool busy = Talking(speaker.GetReference(), akSpeaker, akScene)
  While busy && waited < afPatience
    If waited == 0.0 && Tracing()
      TraceWrite("greeting", TraceName(akSpeaker) + "|waits for|" + TraceName(speaker.GetReference()))
    EndIf
    Utility.Wait(0.5)
    waited += 0.5
    busy = Talking(speaker.GetReference(), akSpeaker, akScene)
  EndWhile
  If busy && Tracing()
    TraceWrite("greeting", TraceName(akSpeaker) + "|gave up|" + TraceName(speaker.GetReference()))
  EndIf
  Return !busy
EndFunction

; fallout4: new
Bool Function OpenGreeting(Scene akGreeting, ObjectReference akSpeaker) Global
  {The player's activation or a force greet opens akSpeaker's talk with the shared GREETING scene, once another actor's conversation has ended (SpeakerFree); False when that one never ends. A GREETING scene still playing (a talk cut off, or one saved mid-talk) is stopped first, since OpenConversation does nothing while it plays. See docs/fork/fo4_pipeline.md#greeting-scene}
  If !SpeakerFree(akGreeting, akSpeaker)
    Return False
  EndIf
  If akGreeting.IsPlaying()
    akGreeting.Stop()
    Float waited = 0.0
    While akGreeting.IsPlaying() && waited < 1.0
      Utility.Wait(0.1)
      waited += 0.1
    EndWhile
  EndIf
  OpenConversation(akGreeting, akSpeaker)
  Return True
EndFunction

; fallout4: new
Bool Function Talking(ObjectReference akHolder, ObjectReference akSpeaker, Scene akScene) Global
  {Whether akHolder (not akSpeaker) is still talking with the player: the dialogue gate's speaker while the gate holds (a line of it playing, or the player in its scene), or in a playing scene of akScene's quest other than akScene.}
  If !akHolder || akHolder == akSpeaker
    Return False
  EndIf
  If TalksWithPlayer(akHolder)
    Return True
  EndIf
  Scene current = CurrentScene(akHolder)
  Quest playing = PlayingQuest(current)
  Return playing && current != akScene && playing == akScene.GetOwningQuest()
EndFunction

; fallout4: new
Function StartConversation(Scene akScene, ObjectReference akSpeaker, ObjectReference akListener = None) Global
  {FO3/FNV StartConversation from a script: OpenConversation, but nothing while akSpeaker is already in a conversation (InConversation), as FO3/FNV start none for an actor already talking. Doc's couch timer had queued his exit greeting behind the psych test the player's activation opened. See docs/fork/fo4_pipeline.md#talking-already}
  If akScene && akSpeaker && InConversation(akSpeaker, akScene.GetOwningQuest())
    If Tracing()
      TraceWrite("scene", akScene + "|" + akSpeaker + "|" + akListener + "|already talking")
    EndIf
    Return
  EndIf
  OpenConversation(akScene, akSpeaker, akListener)
EndFunction

; fallout4: new
Bool Function InConversation(ObjectReference akSpeaker, Quest akOwner) Global
  {Whether akSpeaker is in a conversation: the scene the last OpenConversation opened for it still plays, it is in a playing scene of akOwner, or it is the dialogue gate's speaker and the talk goes on (PlayerIsInDialogue).}
  F3NV_State kept = SourceState()
  If kept.Opener == akSpeaker && kept.Opened && kept.Opened.IsPlaying()
    Return True
  EndIf
  Quest playing = PlayingQuest(CurrentScene(akSpeaker))
  If playing && playing == akOwner
    Return True
  EndIf
  Return TalksWithPlayer(akSpeaker)
EndFunction

; fallout4: new
Function OpenConversation(Scene akScene, ObjectReference akSpeaker, ObjectReference akListener = None) Global
  {A conversation opening: the speaker fills alias 0 (Speaker) of the scene's quest, an NPC listener other than the speaker alias 1000 (Listener), and the scene starts; with the player its line starts the menu scene, and its Speech challenges roll (F3NV_State.TalkOpens). Nothing while it plays.}
  If !akScene || !akSpeaker || akScene.IsPlaying()
    Return
  EndIf
  F3NV_State kept = SourceState()
  kept.Opened = akScene
  kept.Opener = akSpeaker
  Quest owner = akScene.GetOwningQuest()
  (owner.GetAlias(0) as ReferenceAlias).ForceRefTo(akSpeaker)
  If akListener && akListener != akSpeaker
    (owner.GetAlias(1000) as ReferenceAlias).ForceRefTo(akListener)
  EndIf
  If !akListener || akListener == Game.GetPlayer()
    kept.TalkOpens(akSpeaker as Actor)
  EndIf
  akScene.Start()
  If Tracing()
    TraceWrite("scene", akScene + "|" + akSpeaker + "|" + akListener + "|" + akScene.IsPlaying())
  EndIf
  If akListener
    Var[] args = new Var[3]
    args[0] = akScene
    args[1] = akSpeaker as Actor
    args[2] = akListener as Actor
    Utility.CallGlobalFunctionNoWait("TES4Polyfill", "EvaluateAfterScene", args)
  EndIf
EndFunction


; fallout4: new
Function PackageDone(Actor akActor, Faction akDone) Global
  {An FO3/FNV quest-gated Once Per Day package, as it completes: the actor joins the package's own hidden faction akDone, which the package's condition excludes, so the actor moves on to its next package as FO3/FNV skip a finished Once Per Day package. See docs/fork/fo4_pipeline.md#once-per-day}
  If !akActor || !akDone
    Return
  EndIf
  akActor.AddToFaction(akDone)
  If Tracing()
    TraceWrite("packagedone", TraceName(akActor) + "|" + akDone)
  EndIf
  akActor.EvaluatePackage()
EndFunction


; fallout4: new
Bool Function WalkUp(Actor akActor, Package akPackage, Scene akWalk, Int aiScene, String asFile, Int aiDone, Int aiPlace, Form akTrigger, Float afReach) Global
  {An FO3/FNV SayTo Dialogue package to the player, as it begins: once the player is in its Trigger Location (InWalkArea; aiPlace -1: none, at once) and its walk-up scene is loaded (found as aiScene of asFile; the build leaves akWalk unfilled, since a property binds None until the scene's quest starts), while it is still the actor's package, the scene plays (the actor walks to the player and says the package's topic), and the actor's DialogueDone mark parks the package (GreetOnce). Returns once the scene has ended, True when it played. See docs/fork/fo4_pipeline.md#say-to-packages}
  If !akWalk && aiScene
    akWalk = Game.GetFormFromFile(aiScene, asFile) as Scene
  EndIf
  If !akActor || akWalk && akWalk.IsPlaying() || !akWalk && !aiScene
    Return False
  EndIf
  While !akWalk || !InWalkArea(akActor, aiPlace, akTrigger, afReach)
    If akActor.GetCurrentPackage() != akPackage || akActor.IsDead()
      If Tracing()
        TraceWrite("walkup", TraceName(akActor) + "|" + aiScene + "|left before the player came in reach")
      EndIf
      Return False
    EndIf
    Utility.Wait(1.0)
    If !akWalk
      akWalk = Game.GetFormFromFile(aiScene, asFile) as Scene
    EndIf
  EndWhile
  StartConversation(akWalk, akActor, Game.GetPlayer())
  Float waited = 0.0
  While !akWalk.IsPlaying() && waited < 1.0
    Utility.Wait(0.1)
    waited += 0.1
  EndWhile
  Bool played = akWalk.IsPlaying()
  If played
    akActor.SetValue(AV("dialoguedone"), aiDone as Float)
  EndIf
  If Tracing()
    TraceWrite("walkup", TraceName(akActor) + "|" + akWalk + "|" + aiDone + "|started " + played)
  EndIf
  waited = 0.0
  While akWalk.IsPlaying() && waited < 600.0
    Utility.Wait(0.5)
    waited += 0.5
  EndWhile
  If Tracing()
    TraceWrite("walkup", TraceName(akActor) + "|" + akWalk + "|ended after " + waited + " s")
  EndIf
  Return played
EndFunction

; fallout4: new
Bool Function ChatArrived(Actor akActor, Package akPackage, Scene akChat, ObjectReference akTarget, Int aiPlace, Form akTrigger, Float afTriggerReach, Float afReach, Float afSpeed, Bool abSeated = False) Global
  {An FO3/FNV Dialogue package aimed at an NPC, once its actor reached its Wait Location (its Travel ended there; with none, near akTarget; abSeated: its Sit began, and it waits to sit): while it runs, waits for akTarget in its Trigger Location (InWalkArea), walks up to akTarget when farther than its Activate Distance afReach (afSpeed 0 walk, 1 run), then plays akChat with akTarget and returns once it has ended, True when it played. It runs until 20 s after akPackage stops being akActor's package, as FO3/FNV re-check a running package only that often. See docs/fork/fo4_pipeline.md#npc-chat-wait and #seat-packages}
  If !akActor || !akTarget || !akChat || akChat.IsPlaying()
    Return False
  EndIf
  Float current = Utility.GetCurrentRealTime()
  While (abSeated && akActor.GetSitState() != 3) || !InWalkArea(akActor, aiPlace, akTrigger, afTriggerReach, akTarget)
    If akActor.GetCurrentPackage() == akPackage
      current = Utility.GetCurrentRealTime()
    EndIf
    If akActor.IsDead() || Utility.GetCurrentRealTime() - current > 20.0
      Return False
    EndIf
    Utility.Wait(1.0)
  EndWhile
  If akActor.GetDistance(akTarget) > afReach
    akActor.PathToReference(akTarget, afSpeed)
  EndIf
  StartConversation(akChat, akActor, akTarget)
  Float waited = 0.0
  While !akChat.IsPlaying() && waited < 1.0
    Utility.Wait(0.1)
    waited += 0.1
  EndWhile
  Bool played = akChat.IsPlaying()
  waited = 0.0
  While akChat.IsPlaying() && waited < 600.0
    Utility.Wait(0.5)
    waited += 0.5
  EndWhile
  If Tracing()
    TraceWrite("chat", TraceName(akActor) + "|" + akChat + "|" + TraceName(akTarget) + "|played " + played + "|ended after " + waited + " s")
  EndIf
  Return played
EndFunction

; fallout4: new
Function StopIdle(Actor akActor) Global
  {FO3/FNV StopIdle and PickIdle: akActor's idle stops (Fallout4.esm ActionIdleStop 0x18BA8); not while it sits or when dead. See docs/fork/fo4_idles.md#stop-idle}
  If akActor && akActor.GetSitState() == 0 && !akActor.IsDead()
    akActor.PlayIdleAction(Game.GetFormFromFile(0x18BA8, "Fallout4.esm") as Action)
  EndIf
EndFunction

; fallout4: new
Function ReleaseLoopIdle(Actor akActor) Global
  {An FO3/FNV speaker idle that outlasts its line, looping forever or counted (F3NV_LoopIdle, as its line begins): once akActor's AI package changes (within an hour), its idle stops (Fallout4.esm ActionIdleStop 0x18BA8), as FO3/FNV end a forever-looping idle when the package moves the actor on; not while it sits. See docs/fork/fo4_idles.md#loop-release}
  If !akActor
    Return
  EndIf
  Package held = akActor.GetCurrentPackage()
  Float waited = 0.0
  While akActor.GetCurrentPackage() == held && !akActor.IsDead() && waited < 3600.0
    Utility.Wait(1.0)
    waited += 1.0
  EndWhile
  StopIdle(akActor)
  If Tracing()
    TraceWrite("loopidle", TraceName(akActor) + "|released after " + waited + " s|" + held + " -> " + akActor.GetCurrentPackage())
  EndIf
EndFunction

; fallout4: new
Function PlayLoopIdle(Actor akActor, Idle akIdle) Global
  {FO3/FNV PlayIdle of an idle a creature loops forever, played on FO4's looping dynamic idle: akActor plays akIdle, and once its AI package changes the idle stops (ReleaseLoopIdle). See docs/fork/fo4_idles.md#creatures}
  If akActor && akActor.PlayIdle(akIdle)
    Var[] args = new Var[1]
    args[0] = akActor
    Utility.CallGlobalFunctionNoWait("TES4Polyfill", "ReleaseLoopIdle", args)
  EndIf
EndFunction

; fallout4: new
Function SwitchIdle(Actor akActor, Idle akIdle, Idle akBridge = None) Global
  {An FO3/FNV line's speaker idle played over the idle an earlier line left running (F3NV_SwitchIdle, as its line begins). akBridge, akIdle on FO4's looping event, may start over a running one-shot (the graph's dyn_ActivationLoop wildcard), and akIdle then starts from it, so akActor goes straight from one pose to the next as in FO3/FNV. Without a bridge, or if it does not start, akActor's idle stops first (Fallout4.esm ActionIdleStop 0x18BA8), which stands it up. akIdle is retried every 0.1 s for up to 2 s; a bridge left looping is stopped. Not while it sits. See docs/fork/fo4_idles.md#idle-switch}
  If !akActor || !akIdle || akActor.GetSitState() != 0 || akActor.IsDead()
    Return
  EndIf
  Bool bridged = akBridge && akActor.PlayIdle(akBridge)
  If !bridged
    StopIdle(akActor)
  EndIf
  Int tries = 0
  Bool played = akActor.PlayIdle(akIdle)
  While !played && tries < 20
    Utility.Wait(0.1)
    tries += 1
    played = akActor.PlayIdle(akIdle)
  EndWhile
  If bridged && !played
    StopIdle(akActor)
  EndIf
  If Tracing()
    TraceWrite("switchidle", TraceName(akActor) + "|" + akIdle + "|bridged " + bridged + "|played " + played + "|" + tries + " retries")
  EndIf
EndFunction

; fallout4: new
Function EndGesture(Actor akActor) Global
  {As an FO3/FNV line ends whose speaker idle loops a count on the Special Idle group (F3NV_GestureIdle): akActor's idle stops (Fallout4.esm ActionIdleStop 0x18BA8), as FO3/FNV's line gestures end with their line; not while it sits. See docs/fork/fo4_idles.md#line-gestures}
  If !akActor || akActor.GetSitState() != 0 || akActor.IsDead()
    Return
  EndIf
  StopIdle(akActor)
  If Tracing()
    TraceWrite("gesture", TraceName(akActor) + "|ended with its line")
  EndIf
EndFunction

; fallout4: new
Function MachineIdle(ObjectReference akMachine, String asClip, Float afSeconds) Global
  {An FNV idle on a talking machine: its look (linked on Fallout4.esm's LinkCustom10, 0x30972) plays asClip, for afSeconds or, at 0, until its idle tree picks another. See docs/fork/fo4_creature_audit.md#talking-machine-idles}
  F3NV_SpeakerLook look = None
  If akMachine
    look = akMachine.GetLinkedRef(Game.GetFormFromFile(0x00030972, "Fallout4.esm") as Keyword) as F3NV_SpeakerLook
  EndIf
  If look
    look.PlayNamed(asClip, afSeconds)
  EndIf
  If Tracing()
    TraceWrite("machineidle", TraceName(akMachine) + "|" + asClip + "|" + afSeconds + " s|look " + look)
  EndIf
EndFunction

; fallout4: new
Bool Function InWalkArea(Actor akActor, Int aiPlace, Form akTrigger, Float afReach, ObjectReference akSubject = None) Global
  {Whether akSubject (None: the player) is in an FO3/FNV Dialogue package's Trigger Location (PLD2 type aiPlace): 0 within afReach of reference akTrigger (0: on it, within its length), 1 in cell akTrigger, 2 or 3 (near its current or editor location, where it waits) within afReach of the actor, 6 within afReach of its linked reference; -1 (none) always. See docs/fork/fo4_pipeline.md#say-to-packages}
  ObjectReference player = akSubject
  If !player
    player = Game.GetPlayer()
  EndIf
  If aiPlace == 0
    ObjectReference center = akTrigger as ObjectReference
    If center && afReach <= 0.0
      Return player.GetDistance(center) <= center.GetLength()
    EndIf
    Return center && player.GetDistance(center) <= afReach
  ElseIf aiPlace == 1
    Return player.GetParentCell() == akTrigger as Cell
  ElseIf aiPlace == 2 || aiPlace == 3
    Return player.GetDistance(akActor) <= afReach
  ElseIf aiPlace == 6
    ObjectReference linked = akActor.GetLinkedRef()
    Return linked && player.GetDistance(linked) <= afReach
  EndIf
  Return True
EndFunction

; fallout4: new
Function TalkerActivate(Scene akGreeting, ObjectReference akTalker, ObjectReference akActionRef) Global
  {FO3/FNV default activation of a talking activator (an intercom): by the player it opens the talker's GREETING (OpenGreeting), said as whoever SetTalkingActivatorActor named; by anyone else, the game's own activation. Fallout 4's own activation of a talking activator opens no greeting.}
  If akActionRef == Game.GetPlayer()
    OpenGreeting(akGreeting, akTalker)
  Else
    akTalker.Activate(akActionRef, true)
  EndIf
EndFunction


; fallout4: new
Function ShowBarterMenu(Actor akVendor, Int aiPercent = 0) Global
  {FNV ShowBarterMenu N, usually run as a line ends: the vendor's talk scene stopped (its dialogue menu closes), then the barter menu once that menu has closed (2 s at most), so barter does not open over the talk. While it is open the player's TES4BarterShift (FalloutHelpers.esl 0x82B) holds N, clamped to 100 either way, which the combat rules perk's barter entries read: buying x (1 - N / 100), selling x (1 + N / 100). See docs/fork/fo4_pipeline.md#barter-prices}
  Scene talk = CurrentScene(akVendor)
  If talk
    talk.Stop()
  EndIf
  Float waited = 0.0
  While UI.IsMenuOpen("DialogueMenu") && waited < 2.0
    Utility.WaitMenuMode(0.1)
    waited += 0.1
  EndWhile
  ActorValue shift = Game.GetFormFromFile(0x0000082B, "FalloutHelpers.esl") as ActorValue
  Actor player = Game.GetPlayer()
  If aiPercent > 100
    aiPercent = 100
  ElseIf aiPercent < -100
    aiPercent = -100
  EndIf
  player.SetValue(shift, aiPercent as Float)
  akVendor.ShowBarterMenu()
  waited = 0.0
  While !UI.IsMenuOpen("BarterMenu") && waited < 2.0
    Utility.WaitMenuMode(0.1)
    waited += 0.1
  EndWhile
  While UI.IsMenuOpen("BarterMenu")
    Utility.WaitMenuMode(0.5)
  EndWhile
  player.SetValue(shift, 0.0)
EndFunction


; fallout4: new
Function RemoveNativeTyped(ObjectReference akFrom, ObjectReference akTo, Bool abSilent, Int aiType) Global
  {The rest of RemoveAllTypedItems for a weapon (40) or ammo (41) code: every item of that Papyrus type akFrom holds, whatever plugin made it (a pack's weapon, Fallout 4's own), as FNV's command takes every WEAP or AMMO. See docs/fork/script_markers.md#removealltypeditems}
  If aiType != 40 && aiType != 41
    Return
  EndIf
  Form[] items = akFrom.GetInventoryItems()
  Int i = 0
  While items && i < items.Length
    If aiType == 40 && items[i] as Weapon || aiType == 41 && items[i] as Ammo
      akFrom.RemoveItem(items[i], -1, abSilent, akTo)
    EndIf
    i += 1
  EndWhile
EndFunction

; fallout4: new
Function RemoveAllTypedItems(ObjectReference akFrom, ObjectReference akTo, Bool abKeepOwner, Bool abSilent, Int aiType, FormList akType, FormList akExcept) Global
  {FNV RemoveAllTypedItems: akFrom's items of type code aiType (akType, the build's list of that type's items; type 0 is every item) move to akTo, or are destroyed without one, except akExcept's and, from the player, quest items. The ownership flag holds only for type 0 (FO4's RemoveItem has none). An empty akType is skipped: FO4's RemoveItem errors on an empty list.}
  If akFrom == None || (aiType != 0 && akType == None)
    Return
  EndIf
  Form[] kept = F3NV_Extender.QuestItems(akFrom)
  If !kept
    kept = new Form[0]
  EndIf
  Int i = 0
  While akExcept && i < akExcept.GetSize() && kept.Length < 128
    kept.Add(akExcept.GetAt(i))
    i += 1
  EndWhile
  Int n = Math.Min(kept.Length, 128) as Int
  Int[] held = new Int[n]
  i = 0
  While i < n
    held[i] = akFrom.GetItemCount(kept[i])
    i += 1
  EndWhile
  If aiType == 0
    akFrom.RemoveAllItems(akTo, abKeepOwner)
  Else
    If akType.GetSize() > 0
      akFrom.RemoveItem(akType, -1, abSilent, akTo)
    EndIf
    RemoveNativeTyped(akFrom, akTo, abSilent, aiType)
  EndIf
  i = 0
  While i < n
    Int taken = held[i] - akFrom.GetItemCount(kept[i])
    If taken > 0 && akTo
      akTo.RemoveItem(kept[i], taken, True, akFrom)
    ElseIf taken > 0
      akFrom.AddItem(kept[i], taken, True)
    EndIf
    i += 1
  EndWhile
EndFunction

; fallout4: replaces IsCurrentFurnitureRef f6c61f4d708a399215280e4a5d17f085ce1bd1aa
Bool Function IsCurrentFurnitureRef(Actor a, ObjectReference akFurniture) Global
  {FO3/FNV IsCurrentFurnitureRef: `a` uses exactly `akFurniture` and is at it: sitting down (sit state 2), seated (3) or wanting to stand (4). Fallout 4 names the furniture while the actor still walks there (state 1), and Doc's chair timer then opened the psych test with him standing. Not seated only: FNV names it before the sit, and its scripts' timers (Doc's chair: 2.5 s) cover the sit-down, so waiting for state 3 added the whole sit-down to the pause. See docs/fork/fo4_pipeline.md#furniture-seated}
  Return akFurniture != None && a.GetSitState() >= 2 && a.GetFurnitureReference() == akFurniture
EndFunction

; fallout4: replaces PlayerIsInDialogue cbc5d6e0cee16f47bd63c10aa645c6790d642178
Bool Function PlayerIsInDialogue() Global
  {True while the player and the last stamped speaker (F3NV_State.Talker) are in the same scene (the conversation), or that speaker's last line still plays. Nobody has a scene while the talk goes from one scene to the next, which only the F3NV plugin sees (version 21 and up, F3NV_Busy.Now). Fallout 4 keeps IsInDialogueWithPlayer and the DialogueMenu up for 16-22 s after the talk's scene ends, so neither marks the talk. See docs/fork/fo4_pipeline.md#dialogue-gate}
  F3NV_State kept = SourceState()
  ObjectReference r = kept.Talker
  If r == None
    Return False
  EndIf
  If F4SE.GetPluginVersion("F3NV") >= 21
    Int now = F3NV_Busy.Now()
    If now == 2 || now == 3
      Return True
    EndIf
  EndIf
  Scene talk = Game.GetPlayer().GetCurrentScene()
  If talk != None && r.GetCurrentScene() == talk
    Return True
  EndIf
  Actor ra = r as Actor
  If ra != None && _IsSpeaking(ra)
    Return True
  EndIf
  If kept.TalkOver(r) && Tracing()
    TraceWrite("dialogue gate", "cleared|" + r)
  EndIf
  Return False
EndFunction

; fallout4: replaces _StampTalker 3db219e2c2e15418be35d157d6acb582ad17a105
Function _StampTalker(ObjectReference akSpeakerRef) Global
  {The speaker of a line in the player's dialogue, kept on F3NV_State in one write: two halves on the player were read half-written by a poll, which then cleared them, so the gate never held. See docs/fork/fo4_pipeline.md#gate-speaker}
  SourceState().Talked(akSpeakerRef)
EndFunction

; fallout4: new
Bool Function PlayerTalks() Global
  {Every converted poll pass's dialogue hold (FO3/FNV GameMode stops in the dialogue menu): PlayerIsInDialogue. The F3NV plugin (version 21 and up) says so at once unless only the scripts know; then, or without it, the answer is kept 0.1 s on F3NV_State (StillTalking). See docs/reference/fallout_script_timing.md#dialogue-hold}
  Int now = 0
  If F4SE.GetPluginVersion("F3NV") >= 21
    now = F3NV_Busy.Now()
    If now < 4
      Return now >= 2
    EndIf
  EndIf
  F3NV_State kept = SourceState()
  If kept.Talker != None
    Return kept.StillTalking()
  ElseIf now != 0
    F3NV_Busy.Quiet(now)
  EndIf
  Return False
EndFunction

; fallout4: new
Int Function Busy() Global
  {What holds a converted poll pass, asked once a pass: 1 a menu is open (InMenuMode), 2 the player talks (PlayerTalks), 0 neither. See docs/reference/fallout_script_timing.md#busy}
  If F4SE.GetPluginVersion("F3NV") >= 21
    Int now = F3NV_Busy.Now()
    If now % 2 == 1
      Return 1
    ElseIf now < 4
      Return now
    EndIf
  ElseIf InMenuMode()
    Return 1
  EndIf
  If PlayerTalks()
    Return 2
  EndIf
  Return 0
EndFunction

; fallout4: replaces SafeGameModeGate dd045ea97a44be3e5191ad0bc8e4d4c65ef72be7
Bool Function SafeGameModeGate(ObjectReference akRef) Global
  {Whether akRef's poll runs, as FO3/FNV's: it is placed in the world, in an attached cell or with its 3D loaded. The F3NV plugin (version 21 and up) answers in one call; each of the game's three waits a frame. See docs/reference/fallout_script_timing.md#busy}
  If F4SE.GetPluginVersion("F3NV") >= 21
    Return F3NV_Busy.Live(akRef)
  ElseIf !akRef
    Return False
  EndIf
  Cell parentCell = akRef.GetParentCell()
  Return parentCell && (akRef.Is3DLoaded() || parentCell.IsAttached())
EndFunction

; fallout4: new
Int Function IsRefInList(FormList akList, Form akForm) Global
  {xNVSE IsRefInList: 0-based index of akForm (or its base object when akForm is a reference) in akList; -1 if absent.}
  If !akList || !akForm
    Return -1
  EndIf
  Int idx = akList.Find(akForm)
  If idx >= 0
    Return idx
  EndIf
  ObjectReference r = akForm as ObjectReference
  If r
    Return akList.Find(r.GetBaseObject())
  EndIf
  Return -1
EndFunction

; fallout4: new
Int Function ListAddForm(FormList akList, Form akForm) Global
  {xNVSE ListAddForm: adds akForm to akList and returns its 0-based index, or -1 if either is None.}
  If !akList || !akForm
    Return -1
  EndIf
  akList.AddForm(akForm)
  Return akList.Find(akForm)
EndFunction

; fallout4: new
Function AddItemAlt(ObjectReference akTarget, Form akItem, Int aiCount = 1, Float afCondition = 100.0, Bool abEquip = False, Bool abSilent = True) Global
  {JIP LN AddItemAlt: gives akTarget aiCount of akItem (default silent), applying condition when below 100 and equipping when abEquip is True.}
  If !akTarget || !akItem || aiCount <= 0
    Return
  EndIf
  FormList lst = akItem as FormList
  If lst
    F3NV_Items.AddList(akTarget, lst, aiCount, abSilent)
    Return
  EndIf
  If afCondition >= 0.0 && afCondition < 100.0
    F3NV_ConditionCalls.AddWithHealth(akTarget, akItem, aiCount, afCondition / 100.0, abSilent)
  Else
    akTarget.AddItem(akItem, aiCount, abSilent)
  EndIf
  If abEquip
    Actor a = akTarget as Actor
    If a
      a.EquipItem(akItem, False, abSilent)
    EndIf
  EndIf
EndFunction

; fallout4: new
Function EquipItemAlt(Actor akActor, Form akItem, Bool abNoUnequip = False, Bool abSilent = True) Global
  {JIP LN EquipItemAlt: equips akItem on akActor only if akActor already carries it (matching JIP's container check).}
  If akActor && akItem && akActor.GetItemCount(akItem) > 0
    akActor.EquipItem(akItem, abNoUnequip, abSilent)
  EndIf
EndFunction

; fallout4: new
Function FailQuest(Quest akQuest) Global
  {JIP LN FailQuest, for scripts converted before the game was asked itself.}
  F3NV_Extender.FailQuest(akQuest)
EndFunction

; fallout4: new
Int Function SetBit(Int aiData, Int aiBit, Bool abSet = True) Global
  {xNVSE SetBit: sets or clears bit aiBit in aiData via F4SE Math bitwise natives.}
  Int mask = Math.LeftShift(1, aiBit)
  If abSet
    Return Math.LogicalOr(aiData, mask)
  EndIf
  Return Math.LogicalAnd(aiData, Math.LogicalNot(mask))
EndFunction

; fallout4: new
Var[] Function ListToArray(FormList akList) Global
  {xNVSE GetListForms / JIP ListToArray: copies non-None entries of akList into a CRUI_Array list.}
  Var[] arr = CRUI_Array.Construct("Array")
  If !akList
    Return arr
  EndIf
  Int i = 0
  Int n = akList.GetSize()
  While i < n
    Form item = akList.GetAt(i)
    If item
      CRUI_Array.Append(arr, item)
    EndIf
    i += 1
  EndWhile
  Return arr
EndFunction

; fallout4: new
Bool Function ListReplaceForm(FormList akList, Form akOld, Form akNew) Global
  {xNVSE ListReplaceForm: replaces akOld with akNew in akList when present.}
  If !akList || !akOld || !akNew || !akList.HasForm(akOld)
    Return False
  EndIf
  akList.RemoveAddedForm(akOld)
  akList.AddForm(akNew)
  Return True
EndFunction

; fallout4: new
Int Function PlayerDetection() Global
  {JIP LN GetPCDetectionState: 3 (danger) while the player fights, 2 (detected) when anyone but a teammate detects the player, else 0 (hidden). Never 1, caution.}
  If Game.GetPlayer().IsInCombat()
    Return 3
  EndIf
  Actor[] seen = TES4_FalloutCrime.TES4Witnesses()
  Int i = 0
  While i < seen.Length
    If !seen[i].IsPlayerTeammate()
      Return 2
    EndIf
    i += 1
  EndWhile
  Return 0
EndFunction

; fallout4: new
Bool Function ActorDetected(Actor akActor) Global
  {FO3/FNV IsActorDetected: whether any person near akActor, a friend too, detects it. The player and creatures are not asked, as in FO3/FNV. See docs/fork/nvse_script_language.md#actor-detected}
  If !akActor
    Return False
  EndIf
  Int[] kinds = new Int[2]
  kinds[0] = 0x13794
  kinds[1] = 0x6D7B6
  Int k = 0
  While k < kinds.Length
    ObjectReference[] near = akActor.FindAllReferencesWithKeyword(Game.GetFormFromFile(kinds[k], "Fallout4.esm"), 5000.0)
    Int i = 0
    While i < near.Length
      Actor who = near[i] as Actor
      If who && who != akActor && who != Game.GetPlayer() && !who.IsDead() && akActor.IsDetectedBy(who)
        Return True
      EndIf
      i += 1
    EndWhile
    k += 1
  EndWhile
  Return False
EndFunction

; fallout4: new
Float Function ItemRefHealth(ObjectReference akRef, Bool abPercent = False) Global
  {JIP LN GetItemRefCurrentHealth: item condition as 0..1 when abPercent, else 0..100 (1.0/100.0 if untracked).}
  Float health = 1.0
  If akRef
    Float got = CRUI_Condition.GetHealth(Game.GetPlayer(), akRef.GetBaseObject())
    If got >= 0.0
      health = got
    EndIf
  EndIf
  If abPercent
    Return health
  EndIf
  Return health * 100.0
EndFunction

; fallout4: new
Function SetWeaponOut(Actor akActor, Bool abOut) Global
  {JIP LN SetWeaponOut: draws akActor's weapon or puts it away. FO4 drops a request it cannot start at once, so FinishWeapon asks again.
  See: docs/fork/nvse_script_language.md#weapon-out}
  If !akActor || akActor.IsWeaponDrawn() == abOut
    Return
  EndIf
  If abOut
    akActor.DrawWeapon()
  Else
    F3NV_Extender.SetWeaponDrawn(akActor, False)
  EndIf
  Var[] args = new Var[1]
  args[0] = akActor
  Utility.CallGlobalFunctionNoWait("TES4Polyfill", "FinishWeapon", args)
EndFunction

; fallout4: new
Function FinishWeapon(Actor akActor) Global
  {Asks for akActor's refused draw or holster again, twice a second for up to five seconds.}
  Int tries = 10
  Utility.Wait(0.5)
  While tries > 0 && F3NV_Extender.RetryWeapon(akActor)
    tries -= 1
    Utility.Wait(0.5)
  EndWhile
EndFunction

; fallout4: new
Function SetLockedOut(ObjectReference akRef, Bool abLock) Global
  {JIP LN SetLockedOut: locks out a terminal (level 253) or unlocks it when abLock is False.}
  If !akRef
    Return
  EndIf
  If abLock
    akRef.SetLockLevel(253)
    akRef.Lock(True)
  Else
    akRef.Lock(False)
  EndIf
EndFunction

; fallout4: new
Bool Function IsOwned(ObjectReference akRef, Actor akActor = None) Global
  {xNVSE IsOwned: True if akRef is owned by akActor (or by anyone when akActor is None).}
  If !akRef
    Return False
  EndIf
  If akActor
    Return akRef.IsOwnedBy(akActor)
  EndIf
  Return akRef.HasOwner()
EndFunction

; fallout4: new
Function MoveToCell(ObjectReference akRef, Cell akCell, Float afX, Float afY, Float afZ) Global
  {FOSE/JIP MoveToCell: repositions akRef to (afX, afY, afZ) when in akCell (or when akCell is None).}
  If akRef && (!akCell || akRef.GetParentCell() == akCell)
    akRef.SetPosition(afX, afY, afZ)
  EndIf
EndFunction

; fallout4: new
Var[] Function StringsToArray(String[] asItems) Global
  {Copies a Papyrus String[] into a CRUI_Array list (powers xNVSE sv_Split).}
  Var[] arr = CRUI_Array.Construct("Array")
  If !asItems
    Return arr
  EndIf
  Int i = 0
  While i < asItems.Length
    CRUI_Array.Append(arr, asItems[i])
    i += 1
  EndWhile
  Return arr
EndFunction

; fallout4: new
Form Function ListRemoveNthForm(FormList akList, Int aiIndex) Global
  {xNVSE ListRemoveNthForm: removes and returns the form at aiIndex in akList, or None.}
  If !akList || aiIndex < 0 || aiIndex >= akList.GetSize()
    Return None
  EndIf
  Form removed = akList.GetAt(aiIndex)
  If removed
    akList.RemoveAddedForm(removed)
  EndIf
  Return removed
EndFunction

; fallout4: new
Bool Function ListReplaceNthForm(FormList akList, Int aiIndex, Form akNew) Global
  {xNVSE ListReplaceNthForm: replaces the entry at aiIndex in akList with akNew.}
  If !akList || !akNew || aiIndex < 0 || aiIndex >= akList.GetSize()
    Return False
  EndIf
  Form oldForm = akList.GetAt(aiIndex)
  If oldForm
    akList.RemoveAddedForm(oldForm)
  EndIf
  akList.AddForm(akNew)
  Return True
EndFunction

; fallout4: new
Function PlayerRadioOn(ObjectReference akStation = None) Global
  {FNV PipBoyRadio 1 and PipBoyRadio tune: turns the Pip-Boy radio on, at akStation's frequency when given.}
  Game.TurnPlayerRadioOn(True)
  If akStation && akStation.GetRadioFrequency() > 0.0
    Game.SetPlayerRadioFrequency(akStation.GetRadioFrequency())
  EndIf
EndFunction

; fallout4: new
Function SetBaseForm(ObjectReference akRef, Form akBase) Global
  {JIP LN SetBaseForm, for an item lying in the world: a reference of akBase takes akRef's place and owner. See docs/fork/nvse_script_language.md#set-base-form}
  If !akRef || !akBase || akRef.IsDisabled() || akRef.GetBaseObject() == akBase
    Return
  EndIf
  ObjectReference made = akRef.PlaceAtMe(akBase, 1, False, True, False)
  If !made
    Return
  EndIf
  made.MoveTo(akRef)
  If akRef.GetActorRefOwner()
    made.SetActorRefOwner(akRef.GetActorRefOwner())
  ElseIf akRef.GetActorOwner()
    made.SetActorOwner(akRef.GetActorOwner())
  ElseIf akRef.GetFactionOwner()
    made.SetFactionOwner(akRef.GetFactionOwner())
  EndIf
  akRef.Disable()
  made.Enable()
EndFunction

; fallout4: new
Bool Function LeveledListAddForm(Form akList, Form akForm, Int aiLevel = 1, Int aiCount = 1) Global
  {JIP LN LeveledListAddForm: adds akForm to LeveledItem or LeveledActor akList.}
  If !akList || !akForm
    Return False
  EndIf
  LeveledItem li = akList as LeveledItem
  If li
    li.AddForm(akForm, aiLevel, aiCount)
    Return True
  EndIf
  LeveledActor la = akList as LeveledActor
  If la
    la.AddForm(akForm, aiLevel)
    Return True
  EndIf
  Return False
EndFunction

; fallout4: new
Var[] Function PairsToMap(String[] asKeys, String[] asVals, Bool abStringsOnly = False) Global
  {Builds a CRUI_Array StringMap from parallel key/value arrays (powers JIP GetINISection).}
  Var[] arr = CRUI_Array.Construct("StringMap")
  If !asKeys || !asVals
    Return arr
  EndIf
  Int n = asKeys.Length
  If asVals.Length < n
    n = asVals.Length
  EndIf
  Int i = 0
  While i < n
    String val = asVals[i]
    Float num = val as Float
    If !abStringsOnly && (num != 0.0 || val == "0" || val == "0.0" || val == "-0" || val == "-0.0")
      CRUI_Array.Set(arr, asKeys[i], num)
    Else
      CRUI_Array.Set(arr, asKeys[i], val)
    EndIf
    i += 1
  EndWhile
  Return arr
EndFunction

; fallout4: new
Var[] Function ArrayMap(Var[] akKeys, Var[] akValues) Global
  {xNVSE ar_Map: a StringMap, or a Map when the first key is a number, of each of akKeys with the value beside it.}
  Var[] arr
  If akKeys.Length > 1 && !(akKeys[1] is String)
    arr = CRUI_Array.Construct("Map")
  Else
    arr = CRUI_Array.Construct("StringMap")
  EndIf
  Int i = 1
  While i < akKeys.Length
    CRUI_Array.Set(arr, akKeys[i], akValues[i])
    i += 1
  EndWhile
  Return arr
EndFunction

; fallout4: new
Var[] Function ArrayKeys(Var[] akArray) Global
  {xNVSE ar_Keys: returns a CRUI_Array Array containing the keys of akArray in iteration order.}
  Var[] out = CRUI_Array.Construct("Array")
  Int n = CRUI_Array.Size(akArray)
  Int i = 0
  While i < n
    CRUI_Array.Append(out, CRUI_Array.KeyAt(akArray, i))
    i += 1
  EndWhile
  Return out
EndFunction

; fallout4: new
Var[] Function ArrayPacked(Var[] akArray) Global
  {xNVSE ar_Packed: returns a CRUI_Array Array holding all values of akArray at 0..n-1.}
  Var[] out = CRUI_Array.Construct("Array")
  Int n = CRUI_Array.Size(akArray)
  Int i = 0
  While i < n
    CRUI_Array.Append(out, CRUI_Array.ValueAt(akArray, i))
    i += 1
  EndWhile
  Return out
EndFunction

; fallout4: new
Bool Function ArrayCat(Var[] akDest, Var[] akSrc) Global
  {xNVSE ar_Cat: appends akSrc elements (or merges key/value pairs) into akDest.}
  Int dk = CRUI_Array.Kind(akDest)
  Int n = CRUI_Array.Size(akSrc)
  If dk == 0 || n <= 0
    Return dk != 0
  EndIf
  Int i = 0
  While i < n
    If dk == 1
      CRUI_Array.Append(akDest, CRUI_Array.ValueAt(akSrc, i))
    Else
      CRUI_Array.Set(akDest, CRUI_Array.KeyAt(akSrc, i), CRUI_Array.ValueAt(akSrc, i))
    EndIf
    i += 1
  EndWhile
  Return True
EndFunction

; fallout4: new
Bool Function ArrayInsert(Var[] akArray, Int aiIndex, Var akValue) Global
  {xNVSE ar_Insert: inserts akValue at 0-based aiIndex in a CRUI_Array Array.}
  If CRUI_Array.Kind(akArray) != 1 || aiIndex < 0 || aiIndex > CRUI_Array.Size(akArray)
    Return False
  EndIf
  akArray.Insert(akValue, aiIndex + 1)
  Return True
EndFunction

; fallout4: new
Bool Function ArrayInsertRange(Var[] akArray, Int aiIndex, Var[] akSrc) Global
  {xNVSE ar_InsertRange: inserts all values of akSrc at aiIndex in a CRUI_Array Array.}
  If CRUI_Array.Kind(akArray) != 1 || aiIndex < 0 || aiIndex > CRUI_Array.Size(akArray)
    Return False
  EndIf
  Int n = CRUI_Array.Size(akSrc)
  Int i = 0
  While i < n
    akArray.Insert(CRUI_Array.ValueAt(akSrc, i), aiIndex + 1 + i)
    i += 1
  EndWhile
  Return True
EndFunction

; fallout4: new
Bool Function ArrayResize(Var[] akArray, Int aiSize, Var akPad) Global
  {xNVSE ar_Resize: grows (with akPad) or shrinks a CRUI_Array Array to aiSize.}
  If CRUI_Array.Kind(akArray) != 1 || aiSize < 0
    Return False
  EndIf
  Int cur = CRUI_Array.Size(akArray)
  While cur < aiSize && cur < 126
    akArray.Add(akPad)
    cur += 1
  EndWhile
  If cur > aiSize
    akArray.Remove(aiSize + 1, cur - aiSize)
  EndIf
  Return True
EndFunction

; fallout4: new
Var Function ArrayBadKey(Var[] akArray) Global
  {Returns ar_BadStringIndex ("") for a StringMap, else ar_BadNumericIndex (-99999).}
  If CRUI_Array.Kind(akArray) == 3
    Return ""
  EndIf
  Return -99999
EndFunction

; fallout4: new
Var Function ArrayFirst(Var[] akArray) Global
  {xNVSE ar_First: first key of akArray, or bad index when empty/null.}
  If CRUI_Array.Size(akArray) <= 0
    Return ArrayBadKey(akArray)
  EndIf
  Return CRUI_Array.KeyAt(akArray, 0)
EndFunction

; fallout4: new
Var Function ArrayLast(Var[] akArray) Global
  {xNVSE ar_Last: last key of akArray, or bad index when empty/null.}
  Int n = CRUI_Array.Size(akArray)
  If n <= 0
    Return ArrayBadKey(akArray)
  EndIf
  Return CRUI_Array.KeyAt(akArray, n - 1)
EndFunction

; fallout4: new
Var Function ArrayStep(Var[] akArray, Var akKey, Int aiDelta) Global
  {xNVSE ar_Next (aiDelta=1) and ar_Prev (aiDelta=-1): key adjacent to akKey, or bad index.}
  Int n = CRUI_Array.Size(akArray)
  Int kind = CRUI_Array.Kind(akArray)
  If n <= 0
    Return ArrayBadKey(akArray)
  EndIf
  Int idx = -1
  If kind == 1
    Int k = akKey as Int
    If k >= 0 && k < n
      idx = k
    EndIf
  Else
    Int i = 0
    While i < n && idx < 0
      If CRUI_Array.SameKey(kind, CRUI_Array.KeyAt(akArray, i), akKey)
        idx = i
      EndIf
      i += 1
    EndWhile
  EndIf
  Int nextIdx = idx + aiDelta
  If idx < 0 || nextIdx < 0 || nextIdx >= n
    Return ArrayBadKey(akArray)
  EndIf
  Return CRUI_Array.KeyAt(akArray, nextIdx)
EndFunction

; fallout4: new
Var[] Function ArraySort(Var[] akArray, Bool abDesc = False, Bool abAlpha = False) Global
  {xNVSE ar_Sort / ar_SortAlpha: returns a new CRUI_Array Array with values sorted asc/desc.}
  Var[] out = ArrayPacked(akArray)
  Int n = out.Length
  Int i = 2
  While i < n
    Var cur = out[i]
    Int j = i - 1
    Bool moving = True
    While j >= 1 && moving
      Bool swap = False
      If abAlpha
        If abDesc
          swap = (out[j] as String) < (cur as String)
        Else
          swap = (out[j] as String) > (cur as String)
        EndIf
      Else
        If abDesc
          swap = (out[j] as Float) < (cur as Float)
        Else
          swap = (out[j] as Float) > (cur as Float)
        EndIf
      EndIf
      If swap
        out[j + 1] = out[j]
        j -= 1
      Else
        moving = False
      EndIf
    EndWhile
    out[j + 1] = cur
    i += 1
  EndWhile
  Return out
EndFunction

; fallout4: new
Var[] Function ArrayUnique(Var[] akArray) Global
  {xNVSE ar_Unique: returns a new CRUI_Array Array with duplicate values removed.}
  Var[] out = CRUI_Array.Construct("Array")
  Int n = CRUI_Array.Size(akArray)
  Int i = 0
  While i < n
    Var val = CRUI_Array.ValueAt(akArray, i)
    If (CRUI_Array.Find(val, out) as Int) == -99999
      CRUI_Array.Append(out, val)
    EndIf
    i += 1
  EndWhile
  Return out
EndFunction

; fallout4: new
Var[] Function ArrayRange(Int aiStart, Int aiStop, Int aiStep = 1) Global
  {xNVSE ar_Range: returns a CRUI_Array Array of integers from aiStart through aiStop by aiStep.}
  Var[] out = CRUI_Array.Construct("Array")
  If aiStep == 0
    Return out
  EndIf
  Int cur = aiStart
  Int count = 0
  While count < 126 && ((aiStep > 0 && cur <= aiStop) || (aiStep < 0 && cur >= aiStop))
    CRUI_Array.Append(out, cur)
    cur += aiStep
    count += 1
  EndWhile
  Return out
EndFunction

; fallout4: new
Var[] Function ArrayInit(Int aiSize, Var akVal) Global
  {xNVSE ar_Init / ar_Initialize: returns a CRUI_Array Array of aiSize copies of akVal.}
  Var[] out = CRUI_Array.Construct("Array")
  Int i = 0
  While i < aiSize && i < 126
    CRUI_Array.Append(out, akVal)
    i += 1
  EndWhile
  Return out
EndFunction

; fallout4: new
Int Function ArrayCount(Var akValue, Var[] akArray) Global
  {xNVSE ar_Count: counts elements of akArray equal to akValue.}
  Int n = CRUI_Array.Size(akArray)
  Int total = 0
  Int i = 0
  While i < n
    If CRUI_Array.SameValue(CRUI_Array.ValueAt(akArray, i), akValue)
      total += 1
    EndIf
    i += 1
  EndWhile
  Return total
EndFunction

; fallout4: new
Bool Function ArrayEquals(Var[] akA, Var[] akB) Global
  {xNVSE ar_DeepEquals: True when akA and akB have the same kind, size, keys and values.}
  Int kind = CRUI_Array.Kind(akA)
  If kind != CRUI_Array.Kind(akB)
    Return False
  EndIf
  Int n = CRUI_Array.Size(akA)
  If n != CRUI_Array.Size(akB)
    Return False
  EndIf
  Int i = 0
  While i < n
    If !CRUI_Array.SameKey(kind, CRUI_Array.KeyAt(akA, i), CRUI_Array.KeyAt(akB, i))
      Return False
    EndIf
    If !CRUI_Array.SameValue(CRUI_Array.ValueAt(akA, i), CRUI_Array.ValueAt(akB, i))
      Return False
    EndIf
    i += 1
  EndWhile
  Return True
EndFunction

; fallout4: new
Var Function ArrayGetNth(Var[] akArray, Int aiIndex) Global
  {xNVSE ar_GetNth: value at 0-based iteration index aiIndex, or None when out of range.}
  If aiIndex < 0 || aiIndex >= CRUI_Array.Size(akArray)
    Return None
  EndIf
  Return CRUI_Array.ValueAt(akArray, aiIndex)
EndFunction

; fallout4: new
Int Function ArrayDump(Var[] akArray) Global
  {xNVSE ar_Dump / ar_DumpID: logs akArray entries to the Papyrus log and returns its size.}
  Int n = CRUI_Array.Size(akArray)
  Debug.Trace("ar_Dump: size=" + n)
  Int i = 0
  While i < n
    Debug.Trace("  [" + CRUI_Array.KeyAt(akArray, i) + "] = " + CRUI_Array.ValueAt(akArray, i))
    i += 1
  EndWhile
  Return n
EndFunction

; fallout4: new
Var[] Function GetActorsByLevel(Int aiLevel = 0, Cell akCell = None) Global
  {JIP LN GetActorsByProcessingLevel: CRUI_Array of nearby actors (level 0 = loaded high-process actors).}
  Var[] out = CRUI_Array.Construct("Array")
  Int[] types = ActorTypes()
  Actor player = Game.GetPlayer()
  Float radius = 8192.0
  If aiLevel == 0
    radius = 4096.0
  ElseIf aiLevel > 1
    radius = 16384.0
  EndIf
  Int t = 0
  While t < types.Length
    ObjectReference[] found = player.FindAllReferencesWithKeyword(Game.GetFormFromFile(types[t], "Fallout4.esm"), radius)
    Int i = 0
    While i < found.Length && CRUI_Array.Size(out) < 120
      Actor a = found[i] as Actor
      If a && (!akCell || a.GetParentCell() == akCell) && (aiLevel != 0 || a.Is3DLoaded())
        If (CRUI_Array.Find(a, out) as Int) == -99999
          CRUI_Array.Append(out, a)
        EndIf
      EndIf
      i += 1
    EndWhile
    t += 1
  EndWhile
  Return out
EndFunction

; fallout4: new
Var[] Function GetRefs(Int aiFnvType, Int aiDepth, Float afDistance = 0.0, Float afAngle = -1.0, Form akBase = None, ObjectReference akFrom = None, Cell akCell = None) Global
  {xNVSE GetRefs: CRUI_Array of loaded references of an FNV type code (0 any, 200 actors, 201 items).}
  ObjectReference[] refs = F3NV_Extender.RefsInArea(aiFnvType, aiDepth, akCell, afDistance, afAngle, akBase, akFrom)
  Var[] out = CRUI_Array.Construct("Array")
  Int i = 0
  While i < refs.Length
    out.Add(refs[i])
    i += 1
  EndWhile
  Return out
EndFunction

; fallout4: new
Var[] Function GetRefsInCell(Form akCell, Int aiFnvType, Int aiDepth, Float afDistance = 0.0, Float afAngle = -1.0, Form akBase = None, ObjectReference akFrom = None) Global
  {xNVSE GetRefsInCell: GetRefs of akCell and those within aiDepth of it; an empty array when akCell is no cell.}
  Cell middle = akCell as Cell
  If !middle
    Return CRUI_Array.Construct("Array")
  EndIf
  Return GetRefs(aiFnvType, aiDepth, afDistance, afAngle, akBase, akFrom, middle)
EndFunction

; fallout4: new
ScriptObject Function ScriptOf(Form akOwner, String asScripts) Global
  {akOwner's script among asScripts, names separated by |; None when it has none of them.}
  If !akOwner
    Return None
  EndIf
  String[] names = F3NV_Extender.StrSplit(asScripts, "|")
  Int i = 0
  While i < names.Length
    ScriptObject found = akOwner.CastAs(names[i])
    If found
      Return found
    EndIf
    i += 1
  EndWhile
  Return None
EndFunction

; fallout4: new
Function SetScriptVariable(Form akOwner, String asScripts, String asName, Float afValue) Global
  {xNVSE SetVariable: sets the number variable asName of akOwner's script (ScriptOf), as the type it is declared.}
  ScriptObject inst = ScriptOf(akOwner, asScripts)
  If !inst
    Return
  EndIf
  Var held = inst.GetPropertyValue(asName)
  If held is Float
    inst.SetPropertyValue(asName, afValue)
  ElseIf held is Int
    inst.SetPropertyValue(asName, afValue as Int)
  ElseIf held is Bool
    inst.SetPropertyValue(asName, afValue as Bool)
  EndIf
EndFunction

; fallout4: new
Float Function GetScriptVariable(Form akOwner, String asScripts, String asName) Global
  {xNVSE GetVariable: the number variable asName of akOwner's script (ScriptOf); 0.0 without it.}
  ScriptObject inst = ScriptOf(akOwner, asScripts)
  If !inst
    Return 0.0
  EndIf
  Return inst.GetPropertyValue(asName) as Float
EndFunction

; fallout4: new
Form Function GetScriptForm(Form akOwner, String asScripts, String asName) Global
  {xNVSE GetRefVariable: the reference variable asName of akOwner's script (ScriptOf); None without it.}
  ScriptObject inst = ScriptOf(akOwner, asScripts)
  If !inst
    Return None
  EndIf
  Return inst.GetPropertyValue(asName) as Form
EndFunction

; fallout4: new
Bool Function DispatchEvent(String asEvent, Var[] akArgs = None) Global
  {xNVSE DispatchEvent / DispatchEventAlt: invokes all F3NV_Extender custom-event listeners registered for asEvent.}
  Form[] hosts = F3NV_Extender.GetCustomEventHosts(asEvent)
  If !hosts || hosts.Length == 0
    Return False
  EndIf
  String[] scripts = F3NV_Extender.GetCustomEventScripts(asEvent)
  String[] funcs = F3NV_Extender.GetCustomEventFuncs(asEvent)
  Var[] payload = akArgs
  If !payload
    payload = CRUI_Array.Construct("Array")
  EndIf
  Var[] callArgs = new Var[1]
  callArgs[0] = Utility.VarArrayToVar(payload)
  Int i = 0
  While i < hosts.Length
    If hosts[i]
      ScriptObject inst = hosts[i].CastAs(scripts[i])
      If inst
        inst.CallFunctionNoWait(funcs[i], callArgs)
      EndIf
    Else
      Utility.CallGlobalFunctionNoWait(scripts[i], funcs[i], callArgs)
    EndIf
    i += 1
  EndWhile
  Return True
EndFunction

; fallout4: new
Function EngineEvent(Form akHost, String asScript, String asFunc, Form akFirst, Form akSecond) Global
  {F3NV.dll calls this for each listener of F3NV_Extender.ListenForEvent: runs akHost's asScript.asFunc(akFirst, akSecond) on its own thread.}
  ScriptObject inst = akHost.CastAs(asScript)
  If inst
    Var[] args = new Var[2]
    args[0] = akFirst
    args[1] = akSecond
    inst.CallFunctionNoWait(asFunc, args)
  EndIf
EndFunction

; fallout4: new
Function InputEvent(Form akHost, String asScript, String asFunc, Int aiCode) Global
  {F3NV.dll calls this for each listener of F3NV_Extender.ListenForInput: runs akHost's asScript.asFunc(aiCode) on its own thread.}
  ScriptObject inst = akHost.CastAs(asScript)
  If inst
    Var[] args = new Var[1]
    args[0] = aiCode
    inst.CallFunctionNoWait(asFunc, args)
  EndIf
EndFunction

; fallout4: new
Function ActivationEvent(Form akHost, String asScript, String asFunc, Form akRef, Form akBy, Int aiGoing, Int aiHeld) Global
  {F3NV.dll calls this for each handler of F3NV_Extender.ListenForActivation: runs akHost's asScript.asFunc(akRef, akBy, aiGoing) and says whether that stopped activation aiHeld.}
  ScriptObject inst = akHost.CastAs(asScript)
  Bool stops = False
  If inst
    Var[] args = new Var[3]
    args[0] = akRef as ObjectReference
    args[1] = akBy as ObjectReference
    args[2] = aiGoing
    stops = inst.CallFunction(asFunc, args) as Bool
  EndIf
  F3NV_Extender.ActivationAnswered(aiHeld, stops)
EndFunction

; fallout4: new
Function StatEvent(Form akHost, String asScript, String asFunc, Form akWho, Int aiCode, Float afOld, Float afNew) Global
  {F3NV.dll calls this for each listener of F3NV_Extender.ListenForStat: runs akHost's asScript.asFunc on its own thread, akWho first unless it is None, the player.}
  ScriptObject inst = akHost.CastAs(asScript)
  If !inst
    Return
  EndIf
  Int at = (akWho != None) as Int
  Var[] args = new Var[at + 3]
  If akWho
    args[0] = akWho as Actor
  EndIf
  args[at] = aiCode
  args[at + 1] = afOld
  args[at + 2] = afNew
  inst.CallFunctionNoWait(asFunc, args)
EndFunction

; fallout4: new
Function LoopEvent(Form akHost, String asScript, String asFunc, Form akRef, Int aiLoop) Global
  {F3NV.dll calls this for each turn of F3NV_Extender.SetMainLoop: runs akHost's asScript.asFunc(akRef), then says it is done.}
  ScriptObject inst = None
  If akHost
    inst = akHost.CastAs(asScript)
  EndIf
  If inst
    Var[] args = new Var[1]
    args[0] = akRef as ObjectReference
    inst.CallFunction(asFunc, args)
  EndIf
  F3NV_Extender.LoopDone(aiLoop)
EndFunction

; fallout4: new
ObjectReference Function MenuTarget(Int aiMenu) Global
  {JIP LN GetMenuTargetRef: whom or what FNV menu aiMenu is about: a container (1008), the person talked to (1009), the vendor (1053) or the companion of the wheel (1075).}
  If aiMenu == 1009
    Return Game.GetPlayer().GetDialogueTarget()
  ElseIf aiMenu == 1075
    F3NV_CompanionWheel wheel = F3NV_CompanionWheel.Get()
    If wheel
      Return wheel.Chosen()
    EndIf
    Return None
  EndIf
  Return F3NV_Extender.MenuReference(aiMenu)
EndFunction

; fallout4: new
Int Function ActiveMenuMode() Global
  {JIP LN GetActiveMenuMode: returns the FNV menu ID matching the currently open Fallout 4 menu, or 0.}
  If UI.IsMenuOpen("ContainerMenu")
    Return 1008
  ElseIf UI.IsMenuOpen("BarterMenu")
    Return 1053
  ElseIf UI.IsMenuOpen("DialogueMenu")
    Return 1009
  ElseIf UI.IsMenuOpen("MessageBoxMenu")
    Return 1001
  ElseIf UI.IsMenuOpen("SleepWaitMenu")
    Return 1012
  ElseIf UI.IsMenuOpen("LockpickingMenu")
    Return 1014
  ElseIf UI.IsMenuOpen("TerminalMenu")
    Return 1057
  ElseIf UI.IsMenuOpen("LevelUpMenu")
    Return 1027
  ElseIf UI.IsMenuOpen("CookingMenu")
    Return 1077
  ElseIf UI.IsMenuOpen("PauseMenu")
    Return 1004
  ElseIf UI.IsMenuOpen("PipboyMenu")
    Return 1002
  EndIf
  Return 0
EndFunction

; fallout4: new
Actor[] Function Teammates() Global
  {FNV's list of the player's teammates: the companion wheel's, else those the game says follow the player.
  See: docs/fork/nvse_script_language.md#teammates}
  F3NV_State remembered = SourceState()
  Actor[] all
  If remembered && remembered.CompanionWheel as F3NV_CompanionWheel
    all = (remembered.CompanionWheel as F3NV_CompanionWheel).Following()
  EndIf
  If !all
    all = Game.GetPlayerFollowers()
  EndIf
  Actor[] mates = new Actor[0]
  Int i = 0
  While all && i < all.Length
    If all[i] && all[i].IsPlayerTeammate()
      mates.Add(all[i])
    EndIf
    i += 1
  EndWhile
  Return mates
EndFunction

; fallout4: new
Var[] Function TeammateArray() Global
  {JIP LN GetTeammates: the player's teammates as a CRUI_Array.}
  Var[] arr = CRUI_Array.Construct("Array")
  Actor[] mates = Teammates()
  Int i = 0
  While i < mates.Length
    CRUI_Array.Append(arr, mates[i])
    i += 1
  EndWhile
  Return arr
EndFunction

; fallout4: new
String Function StrSlice(String asText, Int aiFrom, Int aiTo) Global
  {xNVSE asText[aiFrom:aiTo]: both ends count, one below 0 is from the end; "" when they are not in the text.}
  Int size = F3NV_Extender.StrLength(asText)
  If aiFrom < 0
    aiFrom += size
  EndIf
  If aiTo < 0
    aiTo += size
  EndIf
  If aiFrom < 0 || aiTo >= size || aiFrom > aiTo
    Return ""
  EndIf
  Return F3NV_Extender.StrSub(asText, aiFrom, aiTo - aiFrom + 1)
EndFunction

; fallout4: new
String Function StrSetSlice(String asText, Int aiFrom, Int aiTo, String asNew) Global
  {asText once xNVSE's asText[aiFrom:aiTo] = asNew set that part of it; unchanged when it is not in the text.}
  If StrSlice(asText, aiFrom, aiTo) == ""
    Return asText
  EndIf
  Int size = F3NV_Extender.StrLength(asText)
  If aiFrom < 0
    aiFrom += size
  EndIf
  If aiTo < 0
    aiTo += size
  EndIf
  String before = ""
  If aiFrom > 0
    before = F3NV_Extender.StrSub(asText, 0, aiFrom)
  EndIf
  Return before + asNew + F3NV_Extender.StrSub(asText, aiTo + 1)
EndFunction

; fallout4: new
Var[] Function LoadedTypeForms(Int aiFnvType) Global
  {JIP LN GetLoadedTypeArray / GLTA: CRUI_Array of up to 120 loaded forms for FNV type code aiFnvType.}
  Return CRUI_Array.FromForms(F3NV_Extender.GetLoadedTypeSlice(aiFnvType, 0, 120))
EndFunction

; fallout4: new
Float Function GetRadiationLevel(Actor akActor) Global
  {FO3/FNV GetRadiationLevel, their rads a second where an actor stands: 1 with an effect of a radiation source
  (DamageTypeRadiation) or irradiated water (WaterRads) on akActor, else 0.}
  Keyword source = Game.GetFormFromFile(0x0004B25C, "Fallout4.esm") as Keyword
  Keyword water = Game.GetFormFromFile(0x000B8586, "Fallout4.esm") as Keyword
  If akActor && (akActor.HasMagicEffectWithKeyword(source) || akActor.HasMagicEffectWithKeyword(water))
    Return 1.0
  EndIf
  Return 0.0
EndFunction

; fallout4: replaces IsModLoaded 065003dfeadbd197cd27314542d1ec0c19a496d8
Bool Function IsModLoaded(String asPlugin) Global
  {FO3/FNV IsModLoaded on Fallout 4: Game.IsPluginInstalled or valid GetModIndex (0..254; 255 = unloaded).}
  Int idx = F3NV_Extender.GetModIndex(asPlugin)
  Return Game.IsPluginInstalled(asPlugin) || (idx >= 0 && idx < 255)
EndFunction
