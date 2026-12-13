ScriptName TES4_FalloutCrime extends Quest Hidden
{FO3/FNV crime hostility, as FalloutNV.exe's assault and murder alarms set it.
A murder of a person by the player or a teammate makes every Track Crime
faction the victim is in the player's enemy, seen or not; an assault (a
creature's death included) only each one the victim, or a live loaded member
of it that detects the player, shares; theft and trespass none. The Story
Manager starts this quest on the kill or assault; it stops first, so the next
event finds it free. TES4TrackCrimeFactions lists every Track Crime faction.
Skyrim keeps each faction's player-enemy flag but has no Papyrus read of it,
so every converted set also records the faction in TES4PlayerEnemyFactions,
which converted reads (GetPCEnemyOfFaction, GetActorFactionPlayerEnemy) test.
See: docs/reference/fallout_crime_and_aggression.md#faction-enmity}

FormList Property TES4TrackCrimeFactions Auto
FormList Property TES4PlayerEnemyFactions Auto

Event OnStoryKillActor(ObjectReference akVictim, ObjectReference akKiller, Location akLocation, Int aiCrimeStatus, Int aiRelationshipRank)
  Stop()
  Actor victim = akVictim as Actor
  Actor killer = akKiller as Actor
  If !victim || !killer || killer != Game.GetPlayer() && !killer.IsPlayerTeammate()
    Return
  ElseIf victim.HasKeyword(Game.GetFormFromFile(0x00013794, "Skyrim.esm") as Keyword)
    TES4VictimFactions(victim, TES4TrackCrimeFactions, TES4PlayerEnemyFactions)
  Else
    TES4AssaultFactions(victim, TES4TrackCrimeFactions, TES4PlayerEnemyFactions)
  EndIf
EndEvent

Event OnStoryAssaultActor(ObjectReference akVictim, ObjectReference akAttacker, Location akLocation, Int aiCrime)
  Stop()
  If aiCrime && akAttacker == Game.GetPlayer()
    TES4AssaultFactions(akVictim as Actor, TES4TrackCrimeFactions, TES4PlayerEnemyFactions)
  EndIf
EndEvent

; A murder: every Track Crime faction (akTracked) akVictim is in becomes the player's enemy.
Function TES4VictimFactions(Actor akVictim, FormList akTracked, FormList akEnemies) Global
  If !akVictim || !akTracked
    Return
  EndIf
  Int i = akTracked.GetSize()
  While i > 0
    i -= 1
    Faction f = akTracked.GetAt(i) as Faction
    If f && akVictim.IsInFaction(f)
      TES4SetEnemy(f, True, akEnemies)
    EndIf
  EndWhile
EndFunction

; An assault on akVictim: each Track Crime faction it is in becomes the player's enemy when akVictim or a witness
; (TES4Witnesses) in that faction detects the player. True when any did, which makes it a major crime.
Bool Function TES4AssaultFactions(Actor akVictim, FormList akTracked, FormList akEnemies) Global
  If !akVictim || !akTracked
    Return False
  EndIf
  Bool seen = TES4Detects(akVictim)
  Actor[] witnesses
  If !seen
    witnesses = TES4Witnesses()
  EndIf
  Bool flagged = False
  Int i = akTracked.GetSize()
  While i > 0
    i -= 1
    Faction f = akTracked.GetAt(i) as Faction
    If f && akVictim.IsInFaction(f) && (seen || TES4MemberOf(witnesses, f))
      TES4SetEnemy(f, True, akEnemies)
      flagged = True
    EndIf
  EndWhile
  Return flagged
EndFunction

; Whether akActor is alive, loaded and detects the player.
Bool Function TES4Detects(Actor akActor) Global
  Actor player = Game.GetPlayer()
  Return akActor && akActor != player && !akActor.IsDead() && akActor.Is3DLoaded() && player.IsDetectedBy(akActor)
EndFunction

; The actors in the player's cell that detect the player (TES4Detects), None after the last.
Actor[] Function TES4Witnesses() Global
  Actor[] found = new Actor[128]
  Cell here = Game.GetPlayer().GetParentCell()
  If !here
    Return found
  EndIf
  Int count = 0
  Int n = here.GetNumRefs(62)
  Int i = 0
  While i < n && count < 128
    Actor someone = here.GetNthRef(i, 62) as Actor
    If TES4Detects(someone)
      found[count] = someone
      count += 1
    EndIf
    i += 1
  EndWhile
  Return found
EndFunction

; The first of akActors (up to a None) in akFaction; None if none.
Actor Function TES4MemberOf(Actor[] akActors, Faction akFaction) Global
  Int i = 0
  While akFaction && i < akActors.Length && akActors[i]
    If akActors[i].IsInFaction(akFaction)
      Return akActors[i]
    EndIf
    i += 1
  EndWhile
  Return None
EndFunction

; Set or clear akFaction's player-enemy flag, keeping akEnemies (the factions flagged) in step.
Function TES4SetEnemy(Faction akFaction, Bool abEnemy, FormList akEnemies) Global
  If !akFaction
    Return
  EndIf
  akFaction.SetPlayerEnemy(abEnemy)
  If akEnemies && abEnemy
    akEnemies.AddForm(akFaction)
  ElseIf akEnemies
    akEnemies.RemoveAddedForm(akFaction)
  EndIf
EndFunction

; [akCaller.]SendAssaultAlarm [akVictim] [akFaction], as FO3/FNV run it: the attacker is the player. The victim
; (TES4AlarmVictim) raises the alarm, and the assault rule (TES4AssaultFactions) decides which of its Track Crime
; factions (akTracked) turn hostile.
; See: docs/reference/fallout_crime_and_aggression.md#send-assault-alarm
Function TES4AssaultAlarm(Actor akCaller, ObjectReference akVictim, Faction akFaction, FormList akTracked, FormList akEnemies) Global
  Actor victim = TES4AlarmVictim(akCaller, akVictim, akFaction)
  If victim
    victim.SendAssaultAlarm()
    TES4AssaultFactions(victim, akTracked, akEnemies)
  EndIf
EndFunction

; SendAssaultAlarm's victim: the caller with neither argument; akVictim when it is an actor other than the player
; (akFaction ignored); else a member of akFaction that detects the player, the caller first (none without akFaction).
Actor Function TES4AlarmVictim(Actor akCaller, ObjectReference akVictim, Faction akFaction) Global
  Actor victim = akVictim as Actor
  If !akVictim && !akFaction
    Return akCaller
  ElseIf victim && victim != Game.GetPlayer()
    Return victim
  ElseIf akFaction && akCaller && akCaller.IsInFaction(akFaction) && TES4Detects(akCaller)
    Return akCaller
  ElseIf akFaction
    Return TES4MemberOf(TES4Witnesses(), akFaction)
  EndIf
  Return None
EndFunction

; Whether akFaction's player-enemy flag is set (GetPCEnemyOfFaction).
Bool Function TES4IsEnemy(Faction akFaction, FormList akEnemies) Global
  Return akFaction && akEnemies && akEnemies.HasForm(akFaction)
EndFunction

; Clear the flag on each flagged faction akActor is in (ClearActorsFactionsPlayerEnemyFlag).
Function TES4ClearActor(Actor akActor, FormList akEnemies) Global
  If !akActor || !akEnemies
    Return
  EndIf
  Int i = akEnemies.GetSize()
  While i > 0
    i -= 1
    Faction f = akEnemies.GetAt(i) as Faction
    If f && akActor.IsInFaction(f)
      TES4SetEnemy(f, False, akEnemies)
    EndIf
  EndWhile
EndFunction

; Whether any flagged faction holds akActor (GetActorFactionPlayerEnemy).
Bool Function TES4AnyEnemy(Actor akActor, FormList akEnemies) Global
  If !akActor || !akEnemies
    Return False
  EndIf
  Int i = akEnemies.GetSize()
  While i > 0
    i -= 1
    Faction f = akEnemies.GetAt(i) as Faction
    If f && akActor.IsInFaction(f)
      Return True
    EndIf
  EndWhile
  Return False
EndFunction
