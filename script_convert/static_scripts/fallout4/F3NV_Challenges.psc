ScriptName F3NV_Challenges extends Quest Hidden
{FNV's challenges: hears each event (its player alias's kills, uses and crippled limbs, Fallout 4's tracked stats, completions, the player's hits each HitSeconds) and hands it to every plugin's challenges (F3NV_ChallengeSource, the game's on this quest), registered in Sources; each counts it into its progress actor value on the player, shows it (its state global) and casts its reward on completion. State: -2/-1 locked (hidden/shown once unlocked), 0 counting but hidden, 1 shown, 2 shown and no longer recurring, 3 and 4 as 1 and 2 once completed. See docs/fork/fo4_pipeline.md#challenges}

Int Property KillEvent = 0 AutoReadOnly
Int Property StatEvent = 1 AutoReadOnly
Int Property UseEvent = 2 AutoReadOnly
Int Property MarkerEvent = 3 AutoReadOnly
Int Property CrippledEvent = 4 AutoReadOnly
Int Property CompletedEvent = 5 AutoReadOnly
Int Property DamageEvent = 6 AutoReadOnly
Int Property CrippleEvent = 10 AutoReadOnly
{The player's hits (F3NV_Hits' kinds): 6 damage dealt, 7 hits, 8 criticals, 9 knockdowns, 10 limbs crippled.}
Int Property AcquireEvent = 11 AutoReadOnly
Int Property CraftEvent = 12 AutoReadOnly
Int Property ScriptedEvent = 15 AutoReadOnly
{Counted only by the converted scripts' IncrementScriptedChallenge (Scripted); no hit kind (F3NV_Hits) reaches it.}
Int Property VATSHit = 14 AutoReadOnly
Int Property DismemberHit = 16 AutoReadOnly
Int Property DisintegrateHit = 17 AutoReadOnly

FormList Property Sources Auto Const
{Every plugin's challenges (F3NV_ChallengeSource quests), each added by its quest as it starts.}
String[] Property StatNames Auto Const
{The Fallout 4 tracked stats counted, each in group StatGroups[k] (one fixed numbering for every plugin).}
Int[] Property StatGroups Auto Const
String[] Property GameStats Auto Const
{FNV's misc stats Fallout 4 has none of (the casino's and Caravan's games, and the totals F3NV's scripts count), each in group GameGroups[k]: CountGame counts them.}
Int[] Property GameGroups Auto Const
Perk Property MissFortune Auto Const
Spell Property FortuneSpell Auto Const
{FNV's Miss Fortune perk and the spell she puts on a target.}
Float Property FortuneOdds = 0.1 Auto Const
{Her chance per V.A.T.S. playback (fVATSFortuneOdds).}
GlobalVariable Property Hardcore Auto Const
{1 while FNV's Hardcore mode is on (a healing item's other amount).}
Weapon Property Fists Auto Const
String Property CompletedText Auto Const
String Property ProgressText Auto Const

Float Property BlastSeconds = 3.0 AutoReadOnly
{How long after an explosion catches an actor a kill of it is credited to the explosion's weapons.}
Int Property BlastSlots = 16 AutoReadOnly

Float Property HitSeconds = 1.0 AutoReadOnly
{Seconds between takes of the player's hits.}

Float Property PlaybackGap = 4.0 AutoReadOnly
{Seconds without a V.A.T.S. hit after which the next one is another playback's.}

Bool Polling
Float FortuneAt
Float Missing
Int[] Seen
Actor[] BlastVictims
FormList[] BlastWeapons
Float[] BlastTimes
Int BlastNext

Event OnQuestInit()
  Ready()
EndEvent

Function Ready()
  {Have this quest's own challenges registered and every stat of StatNames tracked; a save from before either (the quest already running) catches up here.}
  F3NV_ChallengeSource own = (Self as Quest) as F3NV_ChallengeSource
  If own && Sources.Find(own) < 0
    Sources.AddForm(own)
  EndIf
  If !Polling
    Polling = True
    StartTimer(HitSeconds)
  EndIf
  If Seen && Seen.Length == StatNames.Length
    Return
  EndIf
  Seen = new Int[StatNames.Length]
  Int k = 0
  While k < StatNames.Length
    Seen[k] = Game.QueryStat(StatNames[k])
    RegisterForTrackedStatsEvent(StatNames[k], Seen[k] + 1)
    k += 1
  EndWhile
EndFunction

Event OnTimer(Int aiTimerID)
  TakeHits()
  Missing = MissingHealth()
  StartTimer(HitSeconds)
EndEvent

Function TakeHits()
  {Count the player's hits since the last take (none without the F3NV plugin).}
  F3NV_Hits:Hit[] hits = F3NV_Hits.Take(0)
  Int k = 0
  While hits && k < hits.Length
    Actor victim = hits[k].victim as Actor
    If hits[k].kind == VATSHit
      FortuneHit(victim)
    ElseIf hits[k].kind == DismemberHit
      CountGame("Dismembered Limbs", hits[k].amount)
    ElseIf hits[k].kind == DisintegrateHit
      CountGame("Disintegrations", hits[k].amount)
    Else
      Hand(hits[k].kind, -1, hits[k].amount, victim, None, HitWith(victim, hits[k].weaponUsed), hits[k].limb)
    EndIf
    k += 1
  EndWhile
EndFunction

Float Function MissingHealth()
  {How far the player is below full health.}
  Actor player = Game.GetPlayer()
  ActorValue health = Game.GetHealthAV()
  Float share = player.GetValuePercentage(health)
  If share <= 0.0 || share >= 1.0
    Return 0.0
  EndIf
  Float now = player.GetValue(health)
  Return now / share - now
EndFunction

Function Healed(Form akItem)
  {The player used akItem: what it heals, up to the health missing, as FNV's Health From Stimpaks or Food. An instant heal has landed by now, so the last take's missing health counts too.}
  Int k = 0
  While k < Sources.GetSize()
    F3NV_ChallengeSource rows = Sources.GetAt(k) as F3NV_ChallengeSource
    Int i = -1
    If rows && rows.HealItems
      i = rows.HealItems.Find(akItem)
    EndIf
    If i >= 0
      Float left = Math.Max(Missing, MissingHealth())
      Float amount = Math.Min(rows.HealOf(i, Hardcore && Hardcore.GetValue() != 0.0) as Float, left)
      Missing = left - amount
      If rows.HealFood[i]
        CountGame("Health From Food", amount as Int)
      Else
        CountGame("Health From Stimpaks", amount as Int)
      EndIf
      Return
    EndIf
    k += 1
  EndWhile
EndFunction

Function FortuneHit(Actor akVictim)
  {A V.A.T.S. hit of the player's on akVictim: the first of a playback rolls for Miss Fortune.}
  Float now = Utility.GetCurrentRealTime()
  Bool first = now < FortuneAt || now - FortuneAt > PlaybackGap
  FortuneAt = now
  Actor player = Game.GetPlayer()
  If first && FortuneSpell && akVictim && !akVictim.IsDead() && player.HasPerk(MissFortune) && Utility.RandomFloat(0.0, 1.0) < FortuneOdds
    FortuneSpell.Cast(player, akVictim)
    CountGame("Miss Fortunate Occurrences")
  EndIf
EndFunction

Form Function HitWith(Actor akVictim, Form akWeapon)
  {What a hit was made with: its weapon, the weapons of the explosion that caught akVictim, else the fists.}
  If akWeapon
    Return akWeapon
  EndIf
  FormList blast = BlastOf(akVictim)
  If blast
    Return blast
  EndIf
  Return Fists
EndFunction

Event OnTrackedStatsEvent(String asStat, Int aiStatValue)
  Ready()
  Int k = StatNames.Find(asStat)
  If k < 0
    Return
  EndIf
  Int delta = aiStatValue - Seen[k]
  Seen[k] = aiStatValue
  RegisterForTrackedStatsEvent(asStat, aiStatValue + 1)
  If delta > 0
    Note(StatEvent, StatGroups[k], delta, None, None)
  EndIf
  If asStat == "Locations Discovered"
    CheckMarkers()
  EndIf
EndEvent

Function Note(Int aiEvent, Int aiGroup, Int aiAmount, Actor akVictim, Form akItem)
  {Hand aiEvent (a stat event: of group aiGroup) to every plugin's challenges, with the player's weapon, akVictim and akItem.}
  Hand(aiEvent, aiGroup, aiAmount, akVictim, akItem, Held())
EndFunction

Form Function Held()
  {The player's weapon, the fists when none.}
  Weapon held = Game.GetPlayer().GetEquippedWeapon()
  If !held
    Return Fists
  EndIf
  Return held
EndFunction

Function Killed(Actor akVictim)
  {The player killed akVictim: a kill with the weapons of an explosion that caught it (F3NV_ExplosiveHit, given a moment to arrive), else with the weapon held.}
  Form held = Held()
  FormList blast = BlastOf(akVictim)
  If !blast
    Utility.Wait(0.3)
    blast = BlastOf(akVictim)
  EndIf
  If blast
    held = blast
  EndIf
  Hand(KillEvent, -1, 1, akVictim, None, held)
EndFunction

Function Blasted(Actor akVictim, FormList akWeapons)
  {An explosion set off by akWeapons caught akVictim (F3NV_ExplosiveHit); kept BlastSeconds, the oldest of BlastSlots giving way.}
  If !BlastVictims
    BlastVictims = new Actor[16]
    BlastWeapons = new FormList[16]
    BlastTimes = new Float[16]
  EndIf
  Int i = BlastVictims.Find(akVictim)
  If i < 0
    i = BlastNext
    BlastNext = (BlastNext + 1) % BlastSlots
  EndIf
  BlastVictims[i] = akVictim
  BlastWeapons[i] = akWeapons
  BlastTimes[i] = Utility.GetCurrentRealTime()
EndFunction

FormList Function BlastOf(Actor akVictim)
  {The weapons of the explosion that caught akVictim within BlastSeconds, else None.}
  Int i = -1
  If BlastVictims && akVictim
    i = BlastVictims.Find(akVictim)
  EndIf
  If i < 0
    Return None
  EndIf
  Float age = Utility.GetCurrentRealTime() - BlastTimes[i]
  If age < 0.0 || age > BlastSeconds
    Return None
  EndIf
  Return BlastWeapons[i]
EndFunction

Function Hand(Int aiEvent, Int aiGroup, Int aiAmount, Actor akVictim, Form akItem, Form akHeld, ActorValue akLimb = None)
  {Hand aiEvent to every plugin's challenges with akHeld: a weapon, or an explosion's list of weapons; akLimb the limb hit.}
  Ready()
  Int k = 0
  While k < Sources.GetSize()
    F3NV_ChallengeSource rows = Sources.GetAt(k) as F3NV_ChallengeSource
    If rows
      rows.Note(aiEvent, aiGroup, aiAmount, akVictim, akItem, akHeld, akLimb)
    EndIf
    k += 1
  EndWhile
EndFunction

Function CountGame(String asStat, Int aiAmount = 1)
  {aiAmount more of FNV misc stat asStat (one of GameStats), as the casino menu and the scripts watching the player report it: count it as that stat's event.}
  Int k = GameStats.Find(asStat)
  If k >= 0 && aiAmount > 0
    Note(StatEvent, GameGroups[k], aiAmount, None, None)
  EndIf
EndFunction

Function RefreshFilters()
  {Re-register the player alias's inventory event filters so newly added plugin acquire-list challenges are heard.}
  F3NV_ChallengesPlayer aliasRef = GetAlias(0) as F3NV_ChallengesPlayer
  If aliasRef
    aliasRef.Listen()
  EndIf
EndFunction

Function CheckMarkers()
  {Count each plugin's discovery challenges whose map marker the player can now travel to.}
  Int k = 0
  While k < Sources.GetSize()
    F3NV_ChallengeSource rows = Sources.GetAt(k) as F3NV_ChallengeSource
    If rows
      rows.CheckMarkers()
    EndIf
    k += 1
  EndWhile
EndFunction

Function Scripted(GlobalVariable akState, Int aiAmount = 1)
  {IncrementScriptedChallenge: aiAmount more of the scripted challenge whose state global is akState, in whichever plugin's challenges hold it.}
  Ready()
  Int k = 0
  While akState && k < Sources.GetSize()
    F3NV_ChallengeSource rows = Sources.GetAt(k) as F3NV_ChallengeSource
    If rows
      rows.AddScripted(akState, aiAmount)
    EndIf
    k += 1
  EndWhile
EndFunction

Function Unlock(GlobalVariable akState) Global
  {UnlockChallenge: a locked challenge (state -2 or -1) starts counting, hidden (0) or shown (1).}
  If akState && akState.GetValue() < 0
    akState.SetValue(akState.GetValue() + 2)
  EndIf
EndFunction

Function StopRecurring(GlobalVariable akState) Global
  {RemoveRecurringFromChallenge: an unlocked challenge completes no more once at its threshold (state 2, or 4 once completed).}
  If akState && akState.GetValue() >= 0 && akState.GetValue() < 2
    akState.SetValue(2)
  ElseIf akState && akState.GetValue() == 3
    akState.SetValue(4)
  EndIf
EndFunction

Bool Function Completed(GlobalVariable akState) Global
  {GetChallengeCompleted: whether the challenge has completed at least once (state 3 or 4).}
  Return akState && akState.GetValue() >= 3
EndFunction
