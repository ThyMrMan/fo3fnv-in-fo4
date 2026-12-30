ScriptName F3NV_NewGame extends Quest Hidden
{The FO3/FNV opening on Fallout 4, run once as this start-game quest starts. A new game first runs Fallout 4's own opening, MQ101 stage 0: its intro movie, then the character creation at the mirror (CreateCharacter), which stands in for the source game's. Once the player leaves the sink the opening's state is undone with the calls vanilla undoes it with (TimeScale, set to the source game's where vaultExitCommonWealthSCRIPT sets 20, SetInCharGen, the chargen skeleton, the mirror sequence flag ending MQ101's lighting timer, directional light and the camera imod as MQ101PlayerScript and MQ101QuestScript, ambient particles as a later MQ101 stage, the HUD mode as MQ03QuestScript, MQ101's and MQ03's input layers deleted), Fallout 4's opening quests are stopped and the source game's first stage (StartQuest, StartStage) is set. A coc from the main menu runs no MQ101 stage 0, so the source game does not start; setting this quest's stage 5 (F3NV_NewGameStart) runs the opening and character creation by hand, stage 10 starts the source game at once. A save where the source game, or Fallout 4's own game, is already under way is left alone.}

Quest Property MQ101 Auto Const
Quest Property MQ102 Auto Const
Quest[] Property OpeningQuests Auto Const
GlobalVariable Property TimeScale Auto Const
Float Property SourceTimeScale = 30.0 Auto Const
{The source game's TimeScale (30 in both games; Fallout 4 runs 20), set as the opening ends.}
Quest Property StartQuest Auto Const
Int Property StartStage = 0 Auto Const
ObjectReference Property OpeningEnd Auto Const
{Enabled as the source game's opening ends (Radio New Vegas, Enclave Radio): the reference its own DLCs watch.}
Quest Property OpeningEndQuest Auto Const
Int Property OpeningEndStage = 0 Auto Const
{A quest stage that also counts as past the opening (FO3's MQ09 60), as its DLCs test.}
String Property IntroMovie = "" Auto Const
{The movie the source game's engine played on New Game (its sIntroMovie, FO3's intro), played as Begin starts the source game; empty when the build ships none (FNV's first stage plays its own).}
ActorValue[] Property Special Auto Const
{Fallout4.esm's seven SPECIAL actor values, in order.}
Float[] Property SpecialStart Auto Const
{Each one's value in the source game's player record.}
Keyword Property AnimArchetypePlayer Auto Const
{The player's own movement archetype, which MQ101 stage 400 gives back after stage 10's fast walk (walk only while holstered).}
Quest Property SleepBonus Auto Const
{Fallout 4's PlayerSleepQuest, whose Well Rested (PlayerSleepScript) the source game's own bed script gives instead; stopped once the source game is under way, which ends its sleep registration.
See: docs/reference/fallout_sleep_wait_travel.md#well-rested}
GlobalVariable Property Hardcore Auto Const
{FNV's Hardcore global (none in Fallout 3): a sleep that runs its course mends Health and every limb in full only while it is off.
See: docs/reference/fallout_sleep_wait_travel.md#sleep-heal}
ActorValue Property Health Auto Const
ActorValue[] Property Limbs Auto Const
{The limb conditions that sleep mends.}
ImageSpaceModifier Property CharGenCameraImod Auto Const
ImageSpaceModifier Property CharGenMirrorImod Auto Const
{MQ101 stage 0's mirror camera effects: the camera one holds until removed (as MQ101PlayerScript removes it).}
Perk Property SkillGates Auto Const
{The hidden perk opening FO4's lock and terminal tiers by the source game's Lockpick and Science skills.}
Perk Property CombatRules Auto Const
{The hidden perk carrying the source game's combat rules: critical hit chance, weapon skill damage and spread.}
ActorValue Property DamageResist Auto Const
{The source game's damage resistance (a percentage; the helper plugin's FalloutDamageResist).}
ActorValue Property DamageThreshold Auto Const
{The source game's damage threshold (FO4's DamageResist).}
ActorValue Property EnergyResist Auto Const
{FO4's EnergyResist, whose damage the source game's threshold also stops.}
Float Property MinDamage Auto Const
{fMinDamMultiplier: the smallest share of a hit that gets through.}
Float Property MaxResist Auto Const
{fMaxArmorRating / 100: the damage resistance cap.}
Keyword[] Property BonusWeapons Auto Const
{The weapon keyword of each source-game skill a perk gives bonus Damage Threshold against.}
ActorValue[] Property BonusThresholds Auto Const
{The helper actor value of that bonus, at the same index.}
ActorValue Property MeleeSkill Auto Const
{FNV's Melee Weapons skill, which a block with a melee weapon adds DT by; None for Fallout 3, whose armor step has no DT.}
ActorValue Property UnarmedSkill Auto Const
{FNV's Unarmed skill, which a block against no weapon or with a hand-to-hand weapon adds DT by.}
Float Property BlockBase Auto Const
{fBlockSkillBase: the DT any block adds.}
Float Property BlockMult Auto Const
{fBlockSkillMult: the DT a block adds per point of the blocker's skill.}
Keyword[] Property WeaponAnims Auto Const
{FNV's weapon animation type keywords, in FNV's order (hand to hand, one-hand melee, two-hand melee, then the rest).}
Float Property FleeBoostRadius = -1.0 Auto Const
{fCombatFleeBoostConfidenceTargetRadius: a fleeing actor whose target is this near steps a confidence tier up; below 0 (unset), FO4's flee rule stays.}
Float Property VatsMaxChance = -1.0 Auto Const
{fVATSMaxChance / 100: the V.A.T.S. hit chance cap before perks; below 0 (unset), FO4's V.A.T.S. chance stays.}
Float Property VatsStealthMult = 1.0 Auto Const
{fVATSStealthMult: a cloaked target's V.A.T.S. hit chance multiplier.}
ActorValue Property Invisibility Auto Const
{FO4's Invisibility, which its Chameleon and Invisibility effects both raise: a cloaked target's.}
ActorValue Property VatsSeesCloaked Auto Const
{Raised on the player by FNV's Enhanced Sensors (perk entry 0x45): no cloak multiplier.}
ActorValue Property LockpickSkill Auto Const
{The source game's Lockpick, Science and Sneak, which its lock, terminal and pickpocket rules read (F3NV_Locks.SetRules).}
ActorValue Property ScienceSkill Auto Const
ActorValue Property SneakSkill Auto Const
Float Property PinBonus = 0.0 Auto Const
{fLockpickBonusHealth: the seconds a bobby pin lasts per point of Lockpick (none in Fallout 3).}
Bool Property HackKarma = False Auto Const
{Fallout 3: starting to hack an owned terminal costs karma.}
Float[] Property PickLockXP Auto Const
{iXPRewardPickLock* and iXPRewardHackComputer*, Very Easy to Very Hard.}
Float[] Property HackXP Auto Const
Spell Property PlayerRules Auto Const
{The source game's base health and run speed against Fallout 4's, as an ability.}
Spell Property AttackSpeed Auto Const
{WeaponSpeedMult 1, the base the perks' attack speed adds to: the engine takes the value as the whole multiplier, and 0 as 1.}
Spell Property LimbsStay Auto Const
{ConditionRateMult -100: a crippled limb of the player's does not mend by itself. See docs/reference/fallout_injury.md#limbs-stay}
ActorValue Property CarryWeight Auto Const
{Nudged when the ability is added, so the engine takes up the new SpeedMult.}
GlobalVariable Property MaxCharacterLevel Auto Const
{The source game's iMaxCharacterLevel, a constant global a DLC setting the cap (Broken Steel) overrides.}
GlobalVariable Property LevelCap Auto Const
{The level from which the player gains no XP (the skill gates perk's Mod Exp is 0), set by SetLevelCap.}
String[] Property CapRaisePlugins Auto Const
{Plugins each raising the cap by CapRaise when installed (FNV's four story DLCs: 5 each).}
Int Property CapRaise = 0 Auto Const
Quest[] Property Stations Auto Const
{The game's radio programs (F3NV_RadioPlaylist): each running one is revived on every load.}
; MQ101QuestScript's timer re-disabling directional light, SSR and god rays each second until var_MirrorSequenceDone.
Int MirrorTimer = 50
Bool Creating = False

Event OnQuestInit()
  TracePlayerHits(Game.GetPlayer())
  GivePerks(Game.GetPlayer())
  RegisterForRemoteEvent(Game.GetPlayer(), "OnPlayerLoadGame")
  RegisterForPlayerSleep()
  If StartQuest.IsRunning() || StartQuest.IsCompleted() || MQ101.IsCompleted() || MQ101.GetStageDone(10)
    Return
  EndIf
  HoldAddOns(true)
  Float waited = 0.0
  While !MQ101.GetStageDone(0) && waited < 5.0
    Utility.Wait(0.5)
    waited += 0.5
  EndWhile
  If MQ101.GetStageDone(0)
    CreateCharacter()
  Else
    HoldAddOns(false)
    Debug.Trace("TES4NewGame|no New Game opening (a coc): the source game waits for setstage FNV_NewGame 5 or 10")
  EndIf
EndEvent

Function HoldAddOns(Bool abHold)
  {The add-ons' startup scripts wait for the opening's end, or run when there is no opening.
  See: docs/fork/fo4_pipeline.md#opening-hold}
  F3NV_PlayerControls controls = TES4Polyfill.Controls()
  If controls && abHold
    controls.HoldOpening(OpeningEnd, OpeningEndQuest, OpeningEndStage)
  ElseIf controls
    controls.ReleaseOpening()
  EndIf
EndFunction

Function RunOpening()
  {Stage 5, for a game begun by a coc: Fallout 4's New Game opening by hand (MQ101 stage 0), then CreateCharacter.}
  If StartQuest.IsRunning() || StartQuest.IsCompleted()
    Return
  EndIf
  MQ101.SetStage(0)
  CreateCharacter()
EndFunction

Function CreateCharacter()
  {Fallout 4's character creation stands in for the source game's: MQ101 stage 0's movie, then its mirror (the
  sex between the two spouses, the face, the body) until the player leaves the sink (MQ101PlayerScript sets
  var_MirrorSequenceDone as it undoes the mirror); then the opening is left and the source game begun.
  Once only: stage 5 and OnQuestInit's wait for MQ101 stage 0 can both call it, and a second Begin racing the
  first restarts the source game's first quest under its running stage fragment.
  See: docs/fork/fo4_pipeline.md#character-creation}
  If Creating
    Return
  EndIf
  Creating = True
  HoldAddOns(true)
  Utility.Wait(1.0)
  While UI.IsMenuOpen("PlayBinkMenu") || UI.IsMenuOpen("LoadingMenu")
    Utility.Wait(0.5)
  EndWhile
  MQ101QuestScript opening = MQ101 as MQ101QuestScript
  While opening.var_MirrorSequenceDone == 0
    Utility.Wait(0.5)
  EndWhile
  Debug.Trace("TES4NewGame|character created: female " + (Game.GetPlayer().GetLeveledActorBase().GetSex() == 1))
  LeaveOpening()
  Begin()
EndFunction

Function Begin()
  {Start the source game: Fallout 4's Well Rested stopped (SleepBonus), the player's SPECIAL, its New Game movie (IntroMovie, skippable), then its first stage,
  whose race menu Fallout 4's character creation stood in for (F3NV_PlayerControls.RaceMenuDone). Once only;
  stage 10 calls it by hand, skipping the creation.}
  If StartQuest.IsRunning() || StartQuest.IsCompleted()
    Return
  EndIf
  HoldAddOns(true)
  SleepBonus.Stop()
  SetStartSpecial()
  TES4Polyfill.Controls().RaceMenuDone = true
  If IntroMovie
    Debug.Trace("TES4NewGame|intro movie " + IntroMovie)
    Game.PlayBink(IntroMovie, True, True, True, True)
  EndIf
  StartQuest.SetStage(StartStage)
  Game.FadeOutGame(False, True, 0.0, 1.0)
EndFunction

Function LeaveOpening()
  {Undo what MQ101 set up (stage 0, and stage 10's fast walk as the player leaves the sink) and stop its quests,
  faded out.}
  Game.FadeOutGame(True, True, 0.0, 0.5, True)
  MQ101QuestScript opening = MQ101 as MQ101QuestScript
  opening.var_MirrorSequenceDone = 1
  opening.CancelTimer(MirrorTimer)
  Game.ForceDisableSSRGodraysDirLight(False, False, False)
  Weather.EnableAmbientParticles()
  CharGenCameraImod.Remove()
  CharGenMirrorImod.Remove()
  If opening.MQ101EnableLayer
    opening.MQ101EnableLayer.Delete()
    opening.MQ101EnableLayer = None
  EndIf
  MQ03QuestScript slice = MQ102 as MQ03QuestScript
  If slice.VSEnableLayer
    slice.VSEnableLayer.Delete()
    slice.VSEnableLayer = None
  EndIf
  Actor player = Game.GetPlayer()
  player.ChangeAnimArchetype(AnimArchetypePlayer)
  Game.SetInCharGen(False, False, False)
  Game.PrecacheCharGenClear()
  Game.SetCharGenHUDMode(0)
  TimeScale.SetValue(SourceTimeScale)
  player.SetHasCharGenSkeleton(False)
  player.RemoveAllItems()
  Int i = 0
  While i < OpeningQuests.Length
    OpeningQuests[i].Stop()
    i += 1
  EndWhile
  MQ101.Stop()
EndFunction

Function SetStartSpecial()
  {The player's SPECIAL as the source game's player record has it (Special[i] at SpecialStart[i]).}
  Actor player = Game.GetPlayer()
  Int i = 0
  While i < Special.Length && i < SpecialStart.Length
    player.SetValue(Special[i], SpecialStart[i])
    i += 1
  EndWhile
EndFunction

Function TracePlayerHits(Actor akPlayer)
  {Hits on the player go to the trace (TES4Polyfill.TraceHit); registered again after each hit and on every load, replacing any registration still pending, so calls from more than one hook keep one.}
  UnregisterForAllHitEvents(akPlayer)
  RegisterForHitEvent(akPlayer)
EndFunction

Event Actor.OnPlayerLoadGame(Actor akSender)
  TracePlayerHits(akSender)
  GivePerks(akSender)
  RegisterForPlayerSleep()
  If StartQuest.IsRunning() || StartQuest.IsCompleted()
    akSender.ChangeAnimArchetype(AnimArchetypePlayer)
    SleepBonus.Stop()
  EndIf
  ReviveStations()
EndEvent

Function ReviveStations()
  {Every running radio program in Stations revived (F3NV_RadioPlaylist.Revive); a running one without that script is traced (TES4Radio). See docs/fork/fo4_radio.md#transmitter-aliases}
  Int i = 0
  While Stations && i < Stations.Length
    F3NV_RadioPlaylist program = Stations[i] as F3NV_RadioPlaylist
    If program && program.IsRunning()
      program.Revive()
    ElseIf !program && Stations[i] && Stations[i].IsRunning()
      Debug.Trace("TES4Radio|" + Utility.GetCurrentRealTime() + "|no playlist|" + Stations[i])
    EndIf
    i += 1
  EndWhile
EndFunction

Event OnPlayerSleepStop(Bool abInterrupted, ObjectReference akBed)
  {The source game's end of sleep: outside Hardcore, a sleep not cut short mends Health and every limb in full.}
  If abInterrupted || !Health || Hardcore && Hardcore.GetValue() != 0.0
    Return
  EndIf
  Actor player = Game.GetPlayer()
  player.RestoreValue(Health, 1000000.0)
  Int i = 0
  While Limbs && i < Limbs.Length
    player.RestoreValue(Limbs[i], 1000000.0)
    i += 1
  EndWhile
EndEvent

Function GivePerks(Actor akPlayer)
  {The player's always-on perks (SkillGates, CombatRules) and ability (PlayerRules), given when this quest starts and on every load, so a save from before a perk existed gets it; and the source game's damage, flee, V.A.T.S. and lock rules handed to the F3NV plugin, which forgets them each session; then the level cap (SetLevelCap).}
  If FleeBoostRadius >= 0.0 && F4SE.GetPluginVersion("F3NV") >= 6
    F3NV_Combat.SetFleeRules(FleeBoostRadius)
  EndIf
  If VatsMaxChance >= 0.0 && F4SE.GetPluginVersion("F3NV") >= 7
    F3NV_Combat.SetVatsRules(VatsMaxChance, VatsStealthMult, Invisibility, VatsSeesCloaked)
  EndIf
  If LockpickSkill && F4SE.GetPluginVersion("F3NV") >= 16
    F3NV_Locks.SetRules(LockpickSkill, ScienceSkill, SneakSkill, PinBonus, HackKarma, PickLockXP, HackXP)
  EndIf
  If DamageThreshold
    F3NV_Damage.SetRules(MinDamage, MaxResist, DamageResist, DamageThreshold, EnergyResist)
    If BonusWeapons
      F3NV_Damage.SetBonuses(BonusWeapons, BonusThresholds)
    EndIf
    If MeleeSkill
      F3NV_Damage.SetArmorStep(BlockBase, BlockMult, MeleeSkill, UnarmedSkill, WeaponAnims)
    EndIf
  EndIf
  If SkillGates && !akPlayer.HasPerk(SkillGates)
    akPlayer.AddPerk(SkillGates)
  EndIf
  If CombatRules && !akPlayer.HasPerk(CombatRules)
    akPlayer.AddPerk(CombatRules)
  EndIf
  If AttackSpeed && !akPlayer.HasSpell(AttackSpeed)
    akPlayer.AddSpell(AttackSpeed, False)
  EndIf
  If LimbsStay && !akPlayer.HasSpell(LimbsStay)
    akPlayer.AddSpell(LimbsStay, False)
  EndIf
  If PlayerRules && !akPlayer.HasSpell(PlayerRules)
    akPlayer.AddSpell(PlayerRules, False)
    akPlayer.ModValue(CarryWeight, 1.0)
    akPlayer.ModValue(CarryWeight, -1.0)
  EndIf
  SetLevelCap()
EndFunction

Function SetLevelCap()
  {LevelCap: MaxCharacterLevel plus CapRaise for each of CapRaisePlugins installed, worked out again on every load
  so a DLC installed or removed counts. See docs/reference/fallout_leveling.md#xp-per-level}
  If !LevelCap || !MaxCharacterLevel
    Return
  EndIf
  Float cap = MaxCharacterLevel.GetValue()
  Int i = 0
  While CapRaisePlugins && i < CapRaisePlugins.Length
    If Game.IsPluginInstalled(CapRaisePlugins[i])
      cap += CapRaise
    EndIf
    i += 1
  EndWhile
  LevelCap.SetValue(cap)
EndFunction

Event OnHit(ObjectReference akTarget, ObjectReference akAggressor, Form akSource, Projectile akProjectile, bool abPowerAttack, bool abSneakAttack, bool abBashAttack, bool abHitBlocked, string apMaterial)
  TES4Polyfill.TraceHit(akTarget, akAggressor, akSource)
  TracePlayerHits(akTarget as Actor)
EndEvent
