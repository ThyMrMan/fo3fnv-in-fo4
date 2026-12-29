ScriptName F3NV_FalloutStandings extends Quest Hidden
{FO3/FNV karma and infamy from the player's kills and crimes on Fallout 4, as the game's engine scores them (character_rules' FalloutRules_Main, read from FalloutNV.exe): a kill's karma by the victim's alignment when a crime-tracking faction claims it; a theft's, unless its owner is evil; a reported murder's major infamy and a kill in a fight's minor one, with each reputation a victim's crime faction answers to; a reported theft or pickpocketing's minor infamy. It also keeps FO3/FNV's crime counts: a reported murder of a person, or an assault that turned a crime-tracking faction hostile, is a major crime, a Minor Crime weapon's assault or a reported theft, pickpocketing or trespass a minor one, each counted against every crime-tracking faction of the victim (or the faction it was against); an NPC's MajorCrimes and MinorCrimes helper actor values hold the sums over its factions, as GetMajorCrimeCount and GetMinorCrimeCount read them, set for the NPCs near the player after each crime and each change of location. It keeps FO3's dispositions toward the player too, in each NPC's Disposition helper actor value, as GetDisposition reads it (ModDisposition). The Story Manager's kill, assault and crime-gold quests (F3NV_FalloutKillEvent, F3NV_FalloutAssaultEvent, F3NV_FalloutCrimeEvent) and the player alias (F3NV_FalloutStandingsPlayer) report here. See docs/fork/fo4_pipeline.md#standings}

GlobalVariable Property Karma Auto Const
{The converted game's karma (TES4Karma).}
FormList Property VeryEvilActors Auto Const
{Actor bases by the alignment their karma gives.}
FormList Property EvilActors Auto Const
FormList Property GoodActors Auto Const
FormList Property VeryGoodActors Auto Const
FormList Property CrimeFactions Auto Const
{Factions that track crime.}
FormList Property MajorCounts Auto Const
{Each crime-tracking faction's count of the player's major crimes against it (a global, in CrimeFactions' order).}
FormList Property MinorCounts Auto Const
{And of minor crimes.}
FormList Property PlayerEnemyFactions Auto Const
{The factions whose player-enemy flag is set (TES4PlayerEnemyFactions, which converted GetPCEnemyOfFaction reads).}
FormList Property EvilFactions Auto Const
{Stealing from these costs no karma.}
FormList[] Property Reputations Auto Const
{Each New Vegas reputation.}
FormList[] Property ReputationFactions Auto Const
{And the crime-tracking factions that answer to it.}
Keyword Property ActorTypeNPC Auto Const
{A person's murder reads the NPC amount, anything else the creature one.}
Keyword Property MinorCrimeWeapon Auto Const
{The keyword the build stamps on a weapon with FO3/FNV's Minor Crime flag (WEAP DNAM Flags2 0x10).}
Float[] Property KillKarmaClaimed Auto Const
{A kill's karma by alignment (neutral, evil, very evil, good, very good) when a crime-tracking faction claims the victim.}
Float[] Property KillKarmaUnclaimed Auto Const
{And when none does.}
Int[] Property KillMurders Auto Const
{1: that alignment's kill is murder, the person or creature amount.}
Float Property KarmaMurderNPC Auto Const
Float Property KarmaMurderCreature Auto Const
Float Property KarmaTheft Auto Const
Float Property KarmaMin Auto Const
Float Property KarmaMax Auto Const
String Property KarmaMajorGained Auto Const
{The game's sKarmaMajorGained, sKarmaMajorLost, sKarmaMinorGained and sKarmaMinorLost: what a karma change shows.}
String Property KarmaMajorLost Auto Const
String Property KarmaMinorGained Auto Const
String Property KarmaMinorLost Auto Const
Float Property KarmaMajorChange = 250.0 Auto Const
{iKarmaChangeThreshold: a change beyond this is major.}
Sound Property KarmaUp Auto Const
{The game's UIKarmaUp and UIKarmaDown.}
Sound Property KarmaDown Auto Const
Float Property InfamyMajor Auto Const
{A reported murder.}
Float Property InfamyMinor Auto Const
{A reported theft or pickpocketing, or a kill in a fight.}
Float Property DispositionBase Auto Const
{The game's fDispActorCharBase: an NPC's disposition toward the player before Charisma.}
Float Property DispositionActorMult Auto Const
{fDispActorCharMult: per point of the NPC's Charisma.}
Float Property DispositionPlayerMult Auto Const
{fDispTargetCharMult: per point of the player's Charisma.}
Float Property SpeechBase = 50.0 Auto Const
{The game's fSpeechChallengeSpeechBase, fSpeechChallengeMultiplier and fSpeechAutoSuccessThreshold: a Speech challenge's chance (SpeechChance).}
Float Property SpeechMult = 1.0 Auto Const
Float Property SpeechAutoSuccess = 0.8 Auto Const
Float Property SpeechDispositionBase = 50.0 Auto Const
{fSpeechChallengeDispositionBase and fSpeechChallengeDispositionMultiplier: the chance's disposition term.}
Float Property SpeechDispositionMult = 2.0 Auto Const
Float Property SpeechFailureBase = 10.0 Auto Const
{fSpeechChallengeFailureBase and fSpeechChallengeFailureMultiplier: what a lost challenge costs (SpeechChallengeLost).}
Float Property SpeechFailureMult = 50.0 Auto Const
Float[] Property SpeechDifficulties Auto Const
{Each Speech challenge level's difficulty, None (0) to Very Hard (5); the globals of the Speech its roll needs and of its chance in percent (SetSpeech).}
GlobalVariable[] Property SpeechNeeds Auto Const
GlobalVariable[] Property SpeechChances Auto Const
Int Property CrimeDays = 3 Auto Const
{The game's iCoolDownTimerSetting: the calendar days a crime keeps the factions it named hostile.}

Int Property NEUTRAL = 0 AutoReadOnly
Int Property EVIL = 1 AutoReadOnly
Int Property VERY_EVIL = 2 AutoReadOnly
Int Property GOOD = 3 AutoReadOnly
Int Property VERY_GOOD = 4 AutoReadOnly
Int Property CRIME_REPORTED = 2 AutoReadOnly
Int Property CRIME_STEAL = 0 AutoReadOnly
Int Property CRIME_PICKPOCKET = 1 AutoReadOnly
Int Property CRIME_TRESPASS = 2 AutoReadOnly
Int Property INFAMY = 0 AutoReadOnly
Float Property NEAR = 8192.0 AutoReadOnly
{How far from the player NPCs get their crime counts set: the loaded area.}
Int Property CRIME_TICK = 1 AutoReadOnly
Float Property CRIME_TICK_SECONDS = 10.0 AutoReadOnly
{How often the crimes are checked (WatchCrimes): FO3/FNV update their crime list every 10 s and a little more.}

; One fact of a crime the player committed: which crime, its game day, and a faction it made the player's enemy or one
; of its people (the victim, or a witness in a faction it named).
Struct CrimeLink
  Int Crime
  Int Day
  Faction Named
  Actor Party
EndStruct

ObjectReference robbed
CrimeLink[] links
Int crimes
Int crimeDay
Actor challenged
Float rolled = 0.5

Function NoteKill(Actor victim, Actor killer, Int crimeStatus)
  {A kill the Story Manager reported, by the player or a teammate. The player's scores karma, and in a fight the minor infamy. A person's murder makes every crime-tracking faction of the victim the player's enemy, seen or not, for as long as the crime lasts (ExpireCrimes: with no witness, a moment), and when reported is a major crime with the major infamy; a creature's death is an assault on it and on its owning faction (Assault). See: docs/fork/fo4_pipeline.md#crime-faction}
  Actor player = Game.GetPlayer()
  If !victim || !killer || killer != player && !killer.IsPlayerTeammate()
    Return
  ElseIf killer == player
    ModKarma(KillKarma(victim))
  EndIf
  Bool person = victim.HasKeyword(ActorTypeNPC)
  If person
    Record(victim, True)
  Else
    Assault(victim, victim.GetFactionOwner())
  EndIf
  If person && crimeStatus == CRIME_REPORTED
    AddInfamy(victim, InfamyMajor)
    CountCrime(victim, None, MajorCounts)
  ElseIf killer == player && player.IsInCombat()
    AddInfamy(victim, InfamyMinor)
  EndIf
EndFunction

Float Function KillKarma(Actor victim)
  {The karma the player's kill of victim scores, by its alignment and whether a crime-tracking faction claims it.}
  Int align = Alignment(victim)
  Form[] sides = CrimeSides(victim)
  If sides.Length == 0
    Return KillKarmaUnclaimed[align]
  ElseIf KillMurders[align] == 1 && victim.HasKeyword(ActorTypeNPC)
    Return KarmaMurderNPC
  ElseIf KillMurders[align] == 1
    Return KarmaMurderCreature
  EndIf
  Return KillKarmaClaimed[align]
EndFunction

Int Function Alignment(Actor victim)
  {The victim's alignment, by its base or, for a leveled actor, the base it was made from.}
  Form base = victim.GetLeveledActorBase()
  Form own = victim.GetActorBase()
  If EvilActors.HasForm(base) || EvilActors.HasForm(own)
    Return EVIL
  ElseIf VeryEvilActors.HasForm(base) || VeryEvilActors.HasForm(own)
    Return VERY_EVIL
  ElseIf GoodActors.HasForm(base) || GoodActors.HasForm(own)
    Return GOOD
  ElseIf VeryGoodActors.HasForm(base) || VeryGoodActors.HasForm(own)
    Return VERY_GOOD
  EndIf
  Return NEUTRAL
EndFunction

Function NoteCrime(Actor victim, Actor criminal, Form against, Int crime)
  {A reported crime the Story Manager heard of: a theft or pickpocketing costs the minor infamy; it, or a trespass, is a minor crime against the victim's factions or the faction.}
  If criminal != Game.GetPlayer()
    Return
  EndIf
  If victim && (crime == CRIME_STEAL || crime == CRIME_PICKPOCKET)
    AddInfamy(victim, InfamyMinor)
  EndIf
  If crime == CRIME_STEAL || crime == CRIME_PICKPOCKET || crime == CRIME_TRESPASS
    CountCrime(victim, against, MinorCounts)
  EndIf
EndFunction

Function NoteAssault(Actor victim, Actor attacker, Int crime)
  {An assault the Story Manager heard of: the player's, when a crime, is one (Assault).}
  If attacker == Game.GetPlayer() && crime != 0
    Assault(victim, None)
  EndIf
EndFunction

Function Assault(Actor victim, Faction owner)
  {The player's assault on victim (owned by the faction owner, or None). With a Minor Crime weapon it is a minor crime and no faction turns hostile; else FO3/FNV's assault rule flags each crime-tracking faction of the victim that the victim, or a witness in it, sees the player from (NameFactions), owner too when a witness is in it, for as long as the crime lasts (ExpireCrimes), and it is a major crime when any was flagged. See: docs/fork/fo4_pipeline.md#crime-faction}
  Weapon held = Game.GetPlayer().GetEquippedWeapon()
  If !victim
    Return
  ElseIf MinorCrimeWeapon && held && held.HasKeyword(MinorCrimeWeapon)
    CountCrime(victim, None, MinorCounts)
    Return
  EndIf
  Actor[] witnesses = NewCrime()
  Bool flagged = NameFactions(victim, TES4_FalloutCrime.TES4Detects(victim), witnesses)
  Bool owned = CrimeFactions.HasForm(owner) && Name(owner, False, witnesses)
  AddParties(victim, witnesses, flagged || owned)
  If owned
    CountCrime(None, owner, MajorCounts)
  EndIf
  If flagged
    CountCrime(victim, None, MajorCounts)
  EndIf
EndFunction

Function AssaultAlarm(Actor caller, ObjectReference target, Faction side)
  {[caller.]SendAssaultAlarm [target] [side] as FO3/FNV run it: the victim (TES4_FalloutCrime.TES4AlarmVictim) raises FO4's alarm, and the assault rule's factions are recorded as a crime (NameFactions); FO4's assault event counts it when FO4 calls it a crime. See: docs/reference/fallout_crime_and_aggression.md#send-assault-alarm}
  Actor victim = TES4_FalloutCrime.TES4AlarmVictim(caller, target, side)
  If victim
    victim.SendAssaultAlarm()
    Record(victim, TES4_FalloutCrime.TES4Detects(victim))
  EndIf
EndFunction

; ---------------------------------------------------------------------------
;  How long a crime lasts: FO3/FNV keep each crime of the player's in a list with its day, the factions it made the
;  player's enemy and its people; it ends once CrimeDays days pass or all its people are dead, and each faction it
;  named that no live crime still names is no longer the player's enemy.
; ---------------------------------------------------------------------------

Bool Function Record(Actor victim, Bool seen)
  {Record a crime against victim naming its crime-tracking factions (NameFactions: every one when seen); whether any was.}
  Actor[] witnesses = NewCrime()
  Bool named = NameFactions(victim, seen, witnesses)
  AddParties(victim, witnesses, named)
  Return named
EndFunction

Actor[] Function NewCrime()
  {Start recording a crime of the player's, today; the witnesses (TES4_FalloutCrime.TES4Witnesses). See: docs/reference/fallout_crime_and_aggression.md#how-long}
  crimes += 1
  crimeDay = Math.Floor(Utility.GetCurrentGameTime())
  If !links
    links = new CrimeLink[0]
  EndIf
  Return TES4_FalloutCrime.TES4Witnesses()
EndFunction

Bool Function NameFactions(Actor victim, Bool seen, Actor[] witnesses)
  {Name each crime-tracking faction of victim in the crime being recorded (Name): every one when seen; whether any was.}
  Bool any = False
  Form[] sides = CrimeSides(victim)
  Int i = sides.Length
  While i > 0
    i -= 1
    If Name(sides[i] as Faction, seen, witnesses)
      any = True
    EndIf
  EndWhile
  Return any
EndFunction

Bool Function Name(Faction f, Bool seen, Actor[] witnesses)
  {When seen, or one of witnesses is in f, make f the player's enemy for the crime being recorded; whether it did.}
  If !f || !seen && !TES4_FalloutCrime.TES4MemberOf(witnesses, f)
    Return False
  EndIf
  TES4_FalloutCrime.TES4SetEnemy(f, True, PlayerEnemyFactions)
  Link(f, None)
  Return True
EndFunction

Function AddParties(Actor victim, Actor[] witnesses, Bool named)
  {When the crime being recorded named a faction, its people: victim and each witness in a faction it named.}
  If !named
    Return
  EndIf
  Link(None, victim)
  Int i = witnesses.Length
  While i > 0
    i -= 1
    If witnesses[i] != victim && InNamed(witnesses[i])
      Link(None, witnesses[i])
    EndIf
  EndWhile
  WatchCrimes()
EndFunction

Bool Function InNamed(Actor someone)
  {Whether someone is in a faction the crime being recorded named.}
  Int i = links.Length
  While i > 0 && links[i - 1].Crime == crimes
    i -= 1
    If links[i].Named && someone.IsInFaction(links[i].Named)
      Return True
    EndIf
  EndWhile
  Return False
EndFunction

Function Link(Faction named, Actor party)
  {Add a fact (a named faction or one of its people) to the crime being recorded.}
  CrimeLink link = new CrimeLink
  link.Crime = crimes
  link.Day = crimeDay
  link.Named = named
  link.Party = party
  links.Add(link)
EndFunction

Function WatchCrimes()
  {Check the crimes in CRIME_TICK_SECONDS (OnTimer) while one is recorded or a faction is the player's enemy.}
  If links && links.Length > 0 || PlayerEnemyFactions.GetSize() > 0
    StartTimer(CRIME_TICK_SECONDS, CRIME_TICK)
  EndIf
EndFunction

Event OnTimer(Int aiTimerID)
  If aiTimerID == CRIME_TICK
    ExpireCrimes()
    KeepEnemies()
    WatchCrimes()
  EndIf
EndEvent

Function ExpireCrimes()
  {End each crime CrimeDays or more days old or whose people are all dead; each faction it named that no live crime names is no longer the player's enemy. See: docs/reference/fallout_crime_and_aggression.md#how-long}
  If !links
    Return
  EndIf
  Int today = Math.Floor(Utility.GetCurrentGameTime())
  Int[] live = new Int[0]
  Int i = links.Length
  While i > 0
    i -= 1
    Actor party = links[i].Party
    If party && !party.IsDead() && today - links[i].Day < CrimeDays && live.Find(links[i].Crime) < 0
      live.Add(links[i].Crime)
    EndIf
  EndWhile
  Faction[] ended = new Faction[0]
  i = links.Length
  While i > 0
    i -= 1
    If live.Find(links[i].Crime) < 0
      If links[i].Named && ended.Find(links[i].Named) < 0
        ended.Add(links[i].Named)
      EndIf
      links.Remove(i)
    EndIf
  EndWhile
  i = ended.Length
  While i > 0
    i -= 1
    If links.FindStruct("Named", ended[i]) < 0
      TES4_FalloutCrime.TES4SetEnemy(ended[i], False, PlayerEnemyFactions)
    EndIf
  EndWhile
EndFunction

Function KeepEnemies()
  {Keep each faction of PlayerEnemyFactions the player's enemy past Fallout 4's own cooldown (iCrimeEnemyCoolDownTimer): FO3/FNV clear the flag only when a crime naming it ends (ExpireCrimes), a script clears it, or the player's alarms stop (TES4_FalloutCrime.TES4StopAlarm).}
  Int i = PlayerEnemyFactions.GetSize()
  While i > 0
    i -= 1
    Faction f = PlayerEnemyFactions.GetAt(i) as Faction
    If f && !f.IsPlayerEnemy()
      f.SetPlayerEnemy(True)
    EndIf
  EndWhile
EndFunction

Function CountCrime(Actor victim, Form against, FormList counts)
  {One more crime in counts against each crime-tracking faction of the victim (with none, against the faction `against`), then the nearby NPCs' sums. Which factions turn hostile the callers decide (NoteKill, Assault). See: docs/fork/fo4_pipeline.md#crime-counts}
  Form[] sides = CrimeSides(victim)
  If !victim && against && CrimeFactions.HasForm(against)
    sides.Add(against)
  EndIf
  Int i = sides.Length
  While i > 0
    i -= 1
    (counts.GetAt(CrimeFactions.Find(sides[i])) as GlobalVariable).Mod(1.0)
  EndWhile
  Refresh()
EndFunction

Function Refresh()
  {Set the NPCs near the player's Disposition (ModDisposition by nothing) and, while any crime is counted, their MajorCrimes and MinorCrimes to the sums of their crime-tracking factions' counts; keep watching the crimes (WatchCrimes). As a new game starts a faction may be listed before its counts (F3NV_State.AddForms): one without both is not asked about.}
  WatchCrimes()
  Int[] hot = new Int[0]
  Int i = Math.Min(MajorCounts.GetSize(), MinorCounts.GetSize()) as Int
  While i > 0
    i -= 1
    If (MajorCounts.GetAt(i) as GlobalVariable).GetValue() > 0.0 || (MinorCounts.GetAt(i) as GlobalVariable).GetValue() > 0.0
      hot.Add(i)
    EndIf
  EndWhile
  ObjectReference[] nearby = Game.GetPlayer().FindAllReferencesWithKeyword(ActorTypeNPC, NEAR)
  Int n = nearby.Length
  While n > 0
    n -= 1
    Actor someone = nearby[n] as Actor
    If someone
      ModDisposition(someone, 0.0)
      If hot.Length > 0
        CountFor(someone, hot)
      EndIf
    EndIf
  EndWhile
EndFunction

Function CountFor(Actor someone, Int[] hot)
  {Set someone's MajorCrimes and MinorCrimes to the sums of the counts of its factions among hot (CrimeFactions indexes).}
  Float majors = 0.0
  Float minors = 0.0
  Int h = hot.Length
  While h > 0
    h -= 1
    If someone.IsInFaction(CrimeFactions.GetAt(hot[h]) as Faction)
      majors += (MajorCounts.GetAt(hot[h]) as GlobalVariable).GetValue()
      minors += (MinorCounts.GetAt(hot[h]) as GlobalVariable).GetValue()
    EndIf
  EndWhile
  someone.SetValue(TES4Polyfill.AV("majorcrimes"), majors)
  someone.SetValue(TES4Polyfill.AV("minorcrimes"), minors)
EndFunction

Function ModDisposition(Actor someone, Float by)
  {FO3's ModDisposition toward the player: someone's kept adjustment (DispositionMod) moves by `by`, no further than keeps its disposition within 0 to 100; its Disposition is then its base (the game's settings times its and the player's Charisma) plus the adjustment, within 0 to 100. See docs/fork/fo4_pipeline.md#disposition}
  If !someone || someone == Game.GetPlayer()
    Return
  EndIf
  ActorValue charisma = Game.GetCharismaAV()
  Float base = DispositionBase + DispositionActorMult * someone.GetValue(charisma) + DispositionPlayerMult * Game.GetPlayer().GetValue(charisma)
  ActorValue kept = TES4Polyfill.AV("dispositionmod")
  Float adjusted = someone.GetValue(kept)
  If by != 0.0
    adjusted = Within(adjusted + by, -base, 100.0 - base)
    someone.SetValue(kept, adjusted)
  EndIf
  someone.SetValue(TES4Polyfill.AV("disposition"), Within(base + adjusted, 0.0, 100.0))
  If by != 0.0 && someone == challenged
    SetSpeech()
  EndIf
EndFunction

Function RollSpeech(Actor speaker)
  {FO3's roll of 0 to 99 for the next Speech challenge speaker is asked (Fallout3.exe 0x8eca60 rolls as the option is chosen): as the player's talk with it opens (F3NV_State.TalkOpens) and as each challenge or failure line ends. See docs/fork/fo4_pipeline.md#speech-challenges}
  challenged = speaker
  If speaker
    ModDisposition(speaker, 0.0)
  EndIf
  rolled = (Utility.RandomInt(0, 99) + 0.5) / 100.0
  If rolled > SpeechAutoSuccess
    rolled = SpeechAutoSuccess + 0.000001
  EndIf
  SetSpeech()
EndFunction

Function SetSpeech()
  {Set each challenge level's globals for the speaker RollSpeech rolled for: SpeechNeeds, the Speech whose chance the roll beats (SpeechChance solved for Speech), which the answer lines test the player's Speech against, and SpeechChances, the chance the dialogue menu shows.}
  Float factor = Liking(challenged)
  Float skill = SpeechSkill()
  Int i = 0
  While SpeechNeeds && i < SpeechNeeds.Length
    Float share = factor * (100.0 - SpeechDifficulties[i]) / 100.0
    Float needed = 1000.0
    If share > 0.0
      needed = SpeechBase + (rolled / share - 1.0) * 100.0 / SpeechMult
    EndIf
    SpeechNeeds[i].SetValue(needed)
    SpeechChances[i].SetValue(Percent(skill * share))
    i += 1
  EndWhile
EndFunction

Function SpeechChallengeLost(Actor speaker, Float difficulty)
  {FO3's lost Speech challenge of difficulty (Fallout3.exe 0x8eca60, 0x601f80): the speaker's disposition toward the player falls by SpeechFailureBase + SpeechFailureMult x (1 - chance / 100), truncated, chance as the roll had it (SpeechChance), a lasting change (ModDisposition). See docs/reference/fallout_dialogue_checks.md#failure-penalty}
  If !speaker || speaker == Game.GetPlayer()
    Return
  EndIf
  ModDisposition(speaker, 0.0)
  Int penalty = (SpeechFailureBase + SpeechFailureMult * (1.0 - SpeechChance(speaker, difficulty) / 100.0)) as Int
  ModDisposition(speaker, -penalty as Float)
EndFunction

Float Function SpeechChance(Actor speaker, Float difficulty)
  {A Speech challenge's chance in percent (Fallout3.exe 0x601ef0): p = (1 + SpeechMult x (Speech - SpeechBase) / 100) x (1 + SpeechDispositionMult x (the speaker's Disposition - SpeechDispositionBase) / 100) x (100 - difficulty) / 100; 100 above SpeechAutoSuccess, else p x 100 rounded. See docs/reference/fallout_dialogue_checks.md#disposition}
  Return Percent(SpeechSkill() * Liking(speaker) * (100.0 - difficulty) / 100.0)
EndFunction

Float Function SpeechSkill()
  {SpeechChance's factor for the player's Speech.}
  Return 1.0 + SpeechMult * (Game.GetPlayer().GetValue(TES4Polyfill.AV("speech")) - SpeechBase) / 100.0
EndFunction

Float Function Liking(Actor speaker)
  {SpeechChance's factor for the speaker's Disposition; 1 for a speaker that is no actor.}
  If !speaker
    Return 1.0
  EndIf
  Return 1.0 + SpeechDispositionMult * (speaker.GetValue(TES4Polyfill.AV("disposition")) - SpeechDispositionBase) / 100.0
EndFunction

Float Function Percent(Float p)
  {SpeechChance's percent of p.}
  If p > SpeechAutoSuccess
    Return 100.0
  EndIf
  Return ((p * 100.0 + 0.5) as Int) as Float
EndFunction

Float Function Within(Float value, Float low, Float high) global
  {value, no lower than low nor higher than high (low wins when they cross).}
  If value > high
    value = high
  EndIf
  If value < low
    value = low
  EndIf
  Return value
EndFunction

Function NoteItem(Form base, Int count, ObjectReference source)
  {count of base the player got from source (None: the world): a theft costs KarmaTheft, seen or not, as FO3/FNV's steal alarm charges it, decided from the owner then (OwnerOf, Theft). A world item's owner is the one the F3NV plugin noted as the player picked it up (F3NV_Theft), so an item a script gave has none. Not a theft: from a person, bought, or a container's worthless items. A container's theft is charged once a visit. See: docs/fork/fo4_pipeline.md#steal-karma}
  Form owner = None
  If source
    owner = OwnerOf(source)
  Else
    owner = F3NV_Theft.PickedUpOwner(base)
  EndIf
  If !owner || source as Actor || UI.IsMenuOpen("BarterMenu") || source && (source == robbed || base.GetGoldValue() * count <= 0)
    Return
  ElseIf !Theft(owner)
    Return
  EndIf
  If source && UI.IsMenuOpen("ContainerMenu")
    robbed = source
  EndIf
  ModKarma(KarmaTheft)
EndFunction

Bool Function Theft(Form owner)
  {Whether taking what owner owns costs karma: owner is not the player, nor a faction the player is in, nor evil.}
  Actor player = Game.GetPlayer()
  Faction side = owner as Faction
  If owner == player.GetActorBase() || side && player.IsInFaction(side)
    Return False
  EndIf
  Return !(EvilFactions.HasForm(owner) || EvilActors.HasForm(owner) || VeryEvilActors.HasForm(owner))
EndFunction

Function ChargeWronged()
  {KarmaTheft for each one the player wronged (F3NV_Theft.Wronged) who is not evil: a lock picked or forced unseen, in FO3 a hack of an owned terminal begun, and each try at a pocket, caught or not. See: docs/fork/fo4_pipeline.md#steal-karma}
  If F4SE.GetPluginVersion("F3NV") < 16
    Return
  EndIf
  Form wronged = F3NV_Theft.Wronged()
  While wronged
    Actor picked = wronged as Actor
    If picked && Alignment(picked) != EVIL && Alignment(picked) != VERY_EVIL || !picked && Theft(wronged)
      ModKarma(KarmaTheft)
    EndIf
    wronged = F3NV_Theft.Wronged()
  EndWhile
EndFunction

Function MenuChanged(Bool open)
  {The container menu opened or closed: a visit to a container ends.}
  If !open
    robbed = None
  EndIf
EndFunction

Form Function OwnerOf(ObjectReference held)
  {The owner of what held holds: its own, else the player's cell's.}
  If held.GetActorOwner()
    Return held.GetActorOwner()
  ElseIf held.GetFactionOwner()
    Return held.GetFactionOwner()
  EndIf
  Cell here = Game.GetPlayer().GetParentCell()
  If here && here.GetActorOwner()
    Return here.GetActorOwner()
  ElseIf here
    Return here.GetFactionOwner()
  EndIf
  Return None
EndFunction

Function ModKarma(Float change)
  {Karma moved by change (kills, theft, the converted scripts' RewardKarma), kept between KarmaMin and KarmaMax (traced as TES4Polyfill.SetKarma traces), then announced as FO3/FNV do, even at the limit (FalloutNV.exe 0x94fd30): the major or minor gained or lost text and the UIKarmaUp or UIKarmaDown sound.}
  If change == 0.0 || !Karma
    Return
  EndIf
  Float value = Karma.GetValue() + change
  If value > KarmaMax
    value = KarmaMax
  ElseIf value < KarmaMin
    value = KarmaMin
  EndIf
  TES4Polyfill.SetKarma(Karma, value)
  Bool major = Math.Abs(change) > KarmaMajorChange
  String text = KarmaMinorLost
  Sound cue = KarmaDown
  If change > 0.0
    text = KarmaMinorGained
    cue = KarmaUp
    If major
      text = KarmaMajorGained
    EndIf
  ElseIf major
    text = KarmaMajorLost
  EndIf
  If text
    Debug.Notification(text)
  EndIf
  If cue
    cue.Play(Game.GetPlayer())
  EndIf
EndFunction

Form[] Function CrimeSides(Actor someone)
  {someone's crime-tracking factions, none without someone: asked at once of the F3NV plugin (version 20 and up), else each of CrimeFactions in turn, two frames apiece. See: docs/fork/fo4_pipeline.md#crime-factions-at-once}
  Form[] sides = new Form[0]
  If !someone
    Return sides
  ElseIf F4SE.GetPluginVersion("F3NV") >= 20
    Return F3NV_Factions.Among(someone, CrimeFactions)
  EndIf
  Int i = CrimeFactions.GetSize()
  While i > 0
    i -= 1
    Faction tracked = CrimeFactions.GetAt(i) as Faction
    If tracked && someone.IsInFaction(tracked)
      sides.Add(tracked)
    EndIf
  EndWhile
  Return sides
EndFunction

Function AddInfamy(Actor victim, Float amount)
  {Infamy with each reputation one of the victim's crime-tracking factions answers to.}
  If amount <= 0.0 || !Reputations
    Return
  EndIf
  Form[] sides = CrimeSides(victim)
  Int i = 0
  While i < Reputations.Length
    Int f = sides.Length
    While f > 0
      f -= 1
      If ReputationFactions[i].HasForm(sides[f])
        TES4_Reputation.AddExact(Reputations[i], INFAMY, amount)
      EndIf
    EndWhile
    i += 1
  EndWhile
EndFunction
