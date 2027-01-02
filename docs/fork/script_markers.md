# Unconverted FNV functions in converted scripts

When `script_convert` meets an FNV function it has no row or handler for, it
writes an inert value plus a `;NE:` (or `;NE: TODO:`) marker. A statement
becomes a comment and does nothing. A read becomes `0`, or, inside an `&&`
chain, drops out of the chain, which makes the guard pass more often
([why](../commentary/script_convert.md#comparing-an-inert-operand)).

That last case is how the casino comp quests broke. FNV writes
`if GetCasinoWinningsLevel GomorrahCasinoData == 1 && SmallFry == 0`; the
converted guard was `If SmallFry == 0`, so the comp branch ran on every poll.
Those passes piled up behind Ringo's trigger on 2026-10-31
([poll overlap](performance.md#poll-overlap)).

- [Census](#census)
- [Ranking](#ranking)
- [Built](#built)
- [Not built](#not-built)
- [Measuring again](#measuring)

## <a id="census"></a>Census (2026-10-31)

Taken over a fresh `python -m script_convert.pipeline export/FalloutNV.esm
--target fallout4` run, before the changes below: **2,156 markers in 740 of
17,482 scripts, naming 134 functions.** "After" is the same run with the
changes below. "In a condition" counts markers on an `If`/`ElseIf` line.
"Where" is the script kind: QS quest script, QF quest stage fragment, TIF topic
info fragment, obj object script, PF package fragment, TM terminal, PM patrol
marker. The last column names the quests a QS/QF/TIF script belongs to, and
for an object script the records carrying it (`ACTI:`, `NPC_:`, `CREA:`).

[Measuring again](#measuring) reproduces the table and the full per-function
script lists.

Built after this census, so not in its "After" column:
[GetAnimAction](#getanimaction) (all 5 markers) and
[SetForceSneak](#setforcesneak). Since
2026-12-31 the game itself answers IsGoreDisabled, IsPlayerMovingIntoNewSpace,
GetShouldAttack, IsInCriticalStage, GetHitLocation and IsPC1stPerson
([engine checks](fo4_pipeline.md#engine-checks)).

| Function | Markers | After | Scripts | In a condition | Where | Quests or records (first 6) |
|---|---:|---:|---:|---:|---|---|
| removealltypeditems | 273 | 0 | 36 | 0 | obj 173 TIF 92 QS 8 | ACTI:TopsFriskingTrigger, ArcadeRetrieveArmorTimer, CREA:FortLupaGladiator, NPC_:vFortGladiatorSlaveAAM, NPC_:vFortGladiatorSlaveCM, VDialogueArcadeGannon (+4) |
| movetomarkerwithfade | 236 | 0 | 80 | 0 | obj 104 QS 68 PF 29 TIF 24 PM 11 | ACTI:VMS38LucyToRoomTrigger01Volume, ACTI:VMS38RedLucyRoomCodeHolder, ACTI:VMS38RedLucyThornCodeHolder, ACTI:VPitFightScriptHolder, ACTI:VStripNorthCodeHolder, ACTI:VVMS21aJoanaFirstTimeCodeHolder (+26) |
| ignorecrime | 185 | 185 | 66 | 0 | obj 145 TIF 33 PF 4 QF 2 QS 1 | ACTI:FortArrivalTrigger, ACTI:VMS35AutoDoc, ACTI:VPitPlayerPositionFight, ACTI:VPitPositionFight, CREA:GSVictorDisabled, NPC_:BCTrooperHostageAAM (+48) |
| killactor | 143 | 0 | 68 | 0 | obj 130 TIF 8 PF 3 QS 2 | ACTI:ControlPanelHeliosTower, ACTI:EdwardsScorpionAttack, ACTI:GenericRandomDismember, ACTI:HeadshotActivator, ACTI:LeftLegDismemberActivator, ACTI:MicroclineRock (+46) |
| setplayerteammate | 139 | 0 | 97 | 0 | TIF 88 QS 29 obj 22 | ACTI:HVBunkerExplosionTrigger, ACTI:VMS18TedReturnTrigger, ACTI:VULPenthouseIntTrigger, CREA:Lily, NPC_:RoseofSharonCassidy, NPC_:VMS18TedGunderson (+14) |
| addachievement | 111 | 111 | 81 | 0 | obj 69 QF 25 TIF 9 QS 8 | ACTI:ControlPanelHeliosTower, AchievementQuest, CREA:DCWorld05Behemoth, CREA:EvergreenMillsBehemoth, CREA:FFMutantCamp01Behemoth, CREA:LDCrSuperMutantBehemothCapitolBuilding (+52) |
| entertrigger | 99 | 5 | 95 | 0 | TIF 92 QS 5 PM 2 | VFactionSquad, VFreeformTheStreet01, VMS30, VMS38, vFreeformForlornHope03 |
| do | 68 | 0 | 26 | 0 | obj 68 | ACTI:ExplosionOffsetZ64Act, ACTI:HVRangerGoBoomTrigger, ACTI:HVRangerRadio, ACTI:SprungTrapBearTrap, ACTI:TrapBabyCarriage, ACTI:TrapBearTrap (+9) |
| setcombatstyle | 54 | 54 | 40 | 0 | TIF 37 obj 17 | CREA:CrSporeCarrierFD4, CREA:CrSporeCarrierFU, CREA:CrSporeCarrierFU2, CREA:CrSporeCarrierFU3, CREA:CrSporeCarrierFU4, CREA:Lily (+9) |
| addformtoformlist | 35 | 0 | 21 | 0 | TIF 35 | VFreeformNellis |
| isimagespaceactive | 32 | 0 | 16 | 32 | obj 26 QS 6 | ArcadeRetrieveArmorTimer, AutoDocTimerQuest, FriendOfTheNightQuest, ImplantTimerQuest, NPC_:1EBertGunnarsson, NPC_:2CDocSawbones (+12) |
| setsecuritronexpression | 32 | 32 | 5 | 0 | TIF 24 obj 7 PM 1 | ACTI:SVMainConsole, CREA:VFSSecuritronGreeter, VDialogueMrHouse, VMQTops |
| forceterminalback | 30 | 30 | 18 | 0 | TM 30 |  |
| movetofade | 27 | 0 | 6 | 0 | TIF 20 obj 6 QS 1 | ACTI:REPCONTopIntercomTrigger, ACTI:vHDVertiBirdEncounter02, NPC_:REPCONGhoul2F, NPC_:REPCONGhoul3F, NPC_:REPCONGhoul4m, NPC_:REPCONGhoul5m (+2) |
| showcaravanmenu | 27 | 27 | 18 | 0 | TIF 27 | VFreeformGoodsprings, vCaravanQuest, vDialogueVegasEast2, vMojave |
| setobjectivedisplayed | 26 | 26 | 20 | 0 | QF 13 obj 8 TIF 3 QS 2 | NPC_:NVNelsonRangerMilo, NPC_:PrimmDeputy, NPC_:PrimmResidentFemale1TEMPLATE, NPC_:PrimmResidentFemale2, NPC_:PrimmResidentMale3, NPC_:PrimmResidentMale4 (+13) |
| setbroadcaststate | 24 | 24 | 16 | 0 | obj 17 TIF 7 | ACTI:BMDJBoothEntryTrigger, ACTI:NVCGRadioActivator, ACTI:nvRepconLaunchButton, NPC_:VMSTopsBillyKnight, NPC_:VMSTopsBruceIsaac, NPC_:VMSTopsLonesomeDrifter (+8) |
| setobjectivecompleted | 21 | 21 | 19 | 0 | QF 6 obj 5 TIF 5 TM 3 QS 2 | ACTI:VCG01SkullBrahminActivator, MISC:VCG01SkullBrahmin, NPC_:AliceMcLafferty, NPC_:PrimmDeputy, NPC_:PrimmResidentFemale1TEMPLATE, NPC_:PrimmResidentFemale2 (+12) |
| pcb | 21 | 21 | 13 | 0 | obj 21 | ACTI:EndingTrigger, ACTI:GenericPurgeCellBufferTrigger, ACTI:VHDIndependentStartTrigger, ACTI:VStripMQEventHolder, ACTI:VStripNorthCodeHolder, ACTI:VStripSouthCodeHolder |
| removefromallfactions | 19 | 0 | 12 | 0 | TIF 18 obj 1 | NPC_:RoseofSharonCassidy, vDialogueGomorrah |
| openteammatecontainer | 19 | 0 | 19 | 0 | TIF 14 obj 5 | NPC_:VMS18HeadWaiter, NPC_:VMS18Marjorie, NPC_:VMS18Mortimer, NPC_:VMS18WhiteGloveAF, NPC_:VMS18WhiteGloveBartender, NPC_:VMS18WhiteGloveCF (+5) |
| resurrectactor | 19 | 0 | 3 | 0 | obj 19 |  |
| setactorfullname | 17 | 17 | 12 | 0 | TIF 11 obj 6 | ACTI:HVDeathTrackerTrigger, ACTI:SVEntranceTrigger, CREA:BMRhonda, CREA:V22Koch, VFreeformFreeside, VMS02 (+1) |
| getcurrentaiprocedure | 17 | 17 | 9 | 17 | PF 16 obj 1 | ACTI:VFSOrrisConcernedTrigger |
| resetinventory | 17 | 17 | 3 | 0 | QS 15 obj 2 | CONT:SafehouseRefrigerator, VEFR00LegionMix2CaesarsHire, VEFR01LegionGood2CaesarsFavor |
| setpackduration | 12 | 12 | 12 | 0 | PF 11 obj 1 | ACTI:HVBathroomStallTrigger |
| getisalerted | 12 | 0 | 1 | 12 | obj 12 |  |
| setrumble | 10 | 10 | 1 | 0 | QS 10 | ControlRumble |
| addspecialpoints | 10 | 10 | 1 | 0 | QF 10 | Generic |
| setcellpublicflag | 10 | 10 | 3 | 0 | obj 8 TIF 2 | ACTI:NVCCSetInteriorsActivator, DOOR:vCCHQDoor, VMS18 |
| startradioconversation | 9 | 9 | 7 | 0 | obj 6 QS 2 TIF 1 | ACTI:HanlonSuicideScript, ACTI:TopsPerformerActivator, ACTI:nvRepconLaunchButton, Lilysmedicinetimer, TACT:FFEU07RadioBeacon, VDialogueRaul (+1) |
| playmusic | 9 | 9 | 9 | 0 | obj 5 QS 2 QF 1 TIF 1 | ACTI:ControlPanelHeliosTower, ACTI:VStripStingerTrigger, FadeToCreditsTimer, VCG00, VEnding, VHDKimballSpeech |
| isplayerinregion | 9 | 9 | 9 | 9 | obj 6 QS 3 | NPC_:VHDCatoHostilius, VEFR00LegionMix2CaesarsHire, VEFR01LegionGood2CaesarsFavor, VMQ03a |
| damageobject | 8 | 0 | 5 | 0 | obj 8 | ACTI:VHDVertibirdKimballEncount01, ACTI:VMS08TrainExitTrigger |
| getfurnituremarkerid | 8 | 8 | 3 | 7 | obj 8 | NPC_:DocMitchell, NPC_:VFSJulieFarkas |
| useweapon | 8 | 8 | 8 | 0 | obj 7 TIF 1 | ACTI:ControlPanelHeliosTower, ACTI:trapDukeNeonFactory01, ACTI:trapDukeNeonFactory02, ACTI:trapDukeNeonFactory03, ACTI:trapDukeNeonFactory04, NPC_:VMS21BigSal (+2) |
| triggerscreensplatter | 8 | 8 | 1 | 0 | QF 8 | VCG00 |
| isdlcinstalled | 8 | 8 | 1 | 8 | QS 8 | VDLCPackQuest |
| getpermanentactorvalue | 7 | 0 | 7 | 7 | obj 7 | MISC:BobbleheadAGL, MISC:BobbleheadCHA, MISC:BobbleheadEND, MISC:BobbleheadINT, MISC:BobbleheadLUK, MISC:BobbleheadPER (+1) |
| islimbgone | 7 | 7 | 4 | 7 | obj 7 | CREA:NVCrGiantMantis, CREA:NVCrGiantMantisEssential, NPC_:1ECookCook, NPC_:1EDriverNephi, NPC_:1EFiendViolet |
| gettalkedtopc | 7 | 7 | 5 | 7 | TIF 4 QS 2 obj 1 | ACTI:FortCaesarTentTrigger, VMQTops, VMQYesMan02, VMS07 |
| getobjectivedisplayed | 7 | 7 | 6 | 7 | obj 5 QS 1 QF 1 | ACTI:VCG01SkullBrahminActivator, MISC:VCG01SkullBrahmin, VMS16b, nVPrimmDeputyConv |
| setquestobject | 7 | 7 | 2 | 0 | QF 6 obj 1 | NPC_:VFSGloriaVanGraff, VMS29a |
| setvatstarget | 7 | 7 | 7 | 0 | obj 7 | ACTI:TrapBabyCarriage, ACTI:TrapComputerBack, ACTI:TrapGrenadeBunch, ACTI:TrapMailboxBomb01, ACTI:TrapTripwire01, ACTI:VHeliosTrapLaserTripwire |
| isweaponinlist | 7 | 0 | 7 | 7 | obj 7 | ACTI:TrapGasFire01, ACTI:V22Cave2DoorBusterTrap, ACTI:V22TrapGasFire01 |
| setcriticalstage | 6 | 6 | 3 | 0 | obj 6 |  |
| sendtrespassalarm | 6 | 0 | 6 | 0 | obj 3 QS 3 | ACTI:VFSAWOffLimitsTrigger, ACTI:VULCashierTrigger, VTopsSecurity, VUltraLuxeSecurity, vDialogueGomorrah |
| getcontainer | 6 | 6 | 3 | 1 | obj 6 | ARMO:NVLegionExplorerAuraToken |
| showblackjackmenuparams | 5 | 5 | 5 | 0 | obj 5 | ACTI:BlackjackTableGomorrah, ACTI:BlackjackTableTheTops |
| getownerlasttarget | 5 | 5 | 5 | 0 | obj 5 | WEAP:WeapCattleProd, WEAP:WeapNVBoxingTape |
| getiscreaturetype | 5 | 5 | 5 | 5 | obj 5 | WEAP:WeapNVBoxingTape |
| ishardcore | 5 | 5 | 5 | 5 | obj 2 QS 2 QF 1 | ACTI:HVBunkerExplosionTrigger, CGTutorial, VNPCFollowers |
| isps3 | 5 | 5 | 5 | 5 | TIF 2 obj 2 QS 1 | ACTI:VERT2NiptonCaravanCodeHolder, ComplexSceneScriptPS3, VDialogueMrHouse, VMQTops |
| getanimaction | 5 | 5 | 5 | 5 | obj 5 | CREA:BMNightkinMobPatrol, CREA:BMNightkinRoadAmbusher, CREA:CrSuperMutant3NightkinGunA, CREA:CrTestSuperMutant1NightkinGunA, CREA:CrTestSuperMutant2Nightkin, CREA:CrTestSuperMutant3Nightkin (+3) |
| showrecipemenu | 5 | 5 | 5 | 0 | obj 4 TIF 1 | VDialogueVeronica |
| isgoredisabled | 5 | 5 | 5 | 5 | obj 5 |  |
| isplayermovingintonewspace | 5 | 5 | 4 | 5 | obj 3 QS 2 | ACTI:EuclidTarget, ACTI:VCCBarkActivator, VEuclidQuest, VMQ03a |
| systemsave | 5 | 5 | 5 | 0 | obj 5 | CREA:L38YesMan, CREA:MrHouse, CREA:NVTESTSYesMan, CREA:VHDYesMan, CREA:YesManMainframe, NPC_:FortCaesar (+2) |
| getshouldattack | 5 | 5 | 4 | 5 | obj 4 QF 1 | ACTI:GSJoeCobbTrigger, ACTI:VMS18TedReturnTrigger, ACTI:VMS33OmertaThugTrigger, VMS13 |
| placeleveledactoratme | 5 | 5 | 2 | 0 | obj 5 |  |
| showroulettemenuparams | 5 | 5 | 5 | 0 | obj 5 | ACTI:GomorrahRouletteTable, ACTI:RouletteTableTheTops, ACTI:RouletteTableUltraLuxe |
| hasbeeneaten | 5 | 5 | 2 | 5 | QS 4 obj 1 | MeatOfChampions, NPC_:VMS18CarlyleStClair |
| setlevel | 5 | 5 | 2 | 0 | QS 4 obj 1 | ACTI:VCG04Activator, PressDemoQuest |
| fireweapon | 5 | 5 | 5 | 0 | obj 5 | ACTI:TrapPitchingMachine01, ACTI:trapShotgun |
| setsecexp | 5 | 5 | 5 | 0 | TIF 5 | vFreeformTheStreet02 |
| sgtm | 5 | 5 | 1 | 0 | obj 5 |  |
| flip | 5 | 5 | 1 | 5 | obj 5 | ACTI:ControlPanelHeliosTower |
| getcasinowinningslevel | 5 | 0 | 5 | 5 | QS 3 obj 2 | VCasinoCompsUltraLuxe, vCasinoCompsGomorrah, vCasinoCompsTheTops |
| getpcmiscstat | 4 | 4 | 2 | 4 | obj 2 QS 2 | CGTutorial |
| isinlist | 4 | 4 | 4 | 4 | obj 4 | ACTI:TrapGasCloudTrigger |
| setnpcradio | 4 | 4 | 3 | 0 | obj 3 QS 1 | CREA:Lily, Lilysmedicinetimer |
| behemoth | 4 | 4 | 4 | 4 | QF 4 | VHDHouseBattle, VHDIndependentBattle, VHDLegionBattle, vHDBattleController |
| getobjectivecompleted | 4 | 4 | 2 | 4 | QF 4 | VMS16b, VMS41 |
| enablenavmesh | 4 | 4 | 1 | 0 | obj 4 |  |
| showslotmachinemenuparams | 4 | 4 | 4 | 0 | obj 4 | ACTI:vGomorrahSlot01, ACTI:vTopsSlot01, ACTI:vVikkiAndVanceSlot01, ACTI:vVikkiAndVanceSlot02, ACTI:vWranglerSlot01, ACTI:vWranglerSlot02 |
| setcs | 4 | 4 | 4 | 0 | obj 3 TIF 1 | NPC_:vHDLVLCLCenturionPowerStation, NPC_:vHDLVLCLLegionaryPowerStation, NPC_:vHDLVLNCRRangerPowerStation, VNPCFollowers |
| addtopic | 4 | 4 | 4 | 0 | TIF 2 obj 1 QS 1 | ACTI:VMS21SalsTrigger, VMS21, vDialogueEDE |
| isincriticalstage | 4 | 4 | 2 | 4 | TIF 4 | VMS29a |
| resetquest | 4 | 0 | 4 | 0 | QS 2 obj 2 | VEFR00LegionMix2CaesarsHire, VEFR01LegionGood2CaesarsFavor |

Under 4 markers each (52 functions, 96 markers): attachashpile 3, setallvisible 3, setnoavoidance 3, placeatreticle 3, getignorecrime 3, playbink 3, setforcesneak 3, pipboyradio 3, setpcsleephours 3, isplayergrabbedref 3, getcurrentaipackage 3, wakeuppc 3, getcontainerinventorycount 3, ispc1stperson 2, addcardtoplayer 2, setallreachable 2, setsceneiscomplex 2, forcesave 2, enableloadingmenu 2, setitemvalue 2, showtutorialmenu 2, agerace 2, setglobaltimemultiplier 2, setscreensplatterfade 2, getplayername 2, autodisplayobjectives 2, showbarbermenu 2, sethardcore 2, setpublic 2, getfriendhit 2, cleardestruction 2, detonateplacedexplosives 1, preloadmagiceffect 1, exitgame 1, setdisposition 1, isidleplaying 1, purgecellbuffers 1, getxpfornextlevel 1, addtagskills 1, showallmapmarkers 1, setpccanusepowerarmor 1, clearscreensplatter 1, resetpipboymanager 1, trapupdate 1, resetxp 1, pipboyradiooff 1, setinchargen 1, setminimaluse 1, isspelltarget 1, ne 1, gethitlocation 1, createdetectionevent 1.

Prose notes, not functions: the source compiler 18, unreachable after Return 13, undeclared var 6.

## <a id="ranking"></a>Ranking by gameplay effect

Ranked by what a player loses, then by count. Tier 1 breaks a quest, a
companion or a reward; tier 2 changes how a scene plays; tier 3 is cosmetic or
has nothing to change on Fallout 4.

| # | Function | Effect while inert | State |
|---|---|---|---|
| 1 | SetPlayerTeammate | Hired companions never become teammates: no command wheel, no shared combat or sneaking. 139 sites, mostly hire/fire lines | [Built](#built) |
| 2 | MoveToMarkerWithFade, MoveToFade | Scripted moves never happen: Pit and Thorn fighters, Strip escorts, Hoover Dam pre-battle Rangers, companions sent to wait. 263 sites | Built |
| 3 | KillActor | Scripted deaths never happen: executions, quest outcomes, gib scenes. 143 sites | Built |
| 4 | EnterTrigger | Code-box scripts never run: the Pit fighter prep (81 sites), Sarah's cash count, the hit-squad boxes. 99 sites | Built for 94 |
| 5 | GetCasinoWinningsLevel | The comp guard lost its winnings term, so comps ran every poll (the Ringo stall) | Built on Fallout 4: the casino's `GetLevel()` (`command_rows_fallout4.py`, [casino](fo4_casino_plan.md#records-built)); other targets read 0 |
| 6 | RemoveAllTypedItems | Weapons are not taken at the Tops, Ultra-Luxe, Gomorrah, Silver Rush and the Fort, and companions' "give back my gear" does nothing. 273 sites | [Built](#removealltypeditems) (Fallout 4) |
| 7 | GetPermanentActorValue | Bobbleheads never raise their S.P.E.C.I.A.L. (the `< 10` guard read `false`) | Built |
| 8 | AddFormToFormList | Nellis boomer-kid gift and grudge lists never fill. 35 sites | Built |
| 9 | OpenTeammateContainer | The companion "let's trade" line opens nothing. 19 sites | Built |
| 10 | RemoveFromAllFactions | VMS21 (Nero, Big Sal) and Cass keep their old factions. 19 sites | Built |
| 11 | ResurrectActor | Resurrected NCR support and quest NPCs stay dead. 19 sites | Built |
| 12 | DamageObject (`do`) | Hoover Dam generators, Tesla chains and traps take no damage. 76 sites | Built |
| 13 | IsImagespaceActive | Fade waits; already passing, now an explicit 0. 32 conditions | Built |
| 14 | IsWeaponInList, GetIsAlerted, SendTrespassAlarm, ResetQuest | Gas traps, Goodsprings gecko checks, casino alarms, emergency-radio quest resets. 29 sites | Built |
| 15 | IgnoreCrime | Fallout 4's own IgnoreCrime is a stub ([R8](research/fo4_target.md)); 185 sites | [Built](fo4_plan_script_functions.md#ignore-crime) through the crime faction |
| 16 | SetObjectiveDisplayed/Completed | The source names objectives its quest never authors (47 sites); correct as inert | Nothing to build |
| 17 | ShowCaravanMenu, Show*MenuParams | Caravan and casino games (41 sites) | Built (`command_rows_fallout4.py`, [casino](fo4_casino_plan.md)) |
| 18 | SetCombatStyle, SetPackDuration, GetCurrentAIProcedure, SetActorFullName, ResetInventory | 117 sites. GetCurrentAIProcedure is built ([reads](#native-read-follow-ups)); SetCombatStyle (`Actor.SetCombatStyle`) and SetActorFullName (F4SE `Form.SetName`) are built on Fallout 4 since f3nv-0.7 (`command_rows_fallout4.py`); the others need remembered state or build data | SetPackDuration, ResetInventory not built ([routes](fo4_plan_script_functions.md#decision-table)) |
| 19 | SetBroadcastState, StartRadioConversation, PlayMusic | Radio and music cues (42 sites) | Radio calls built ([radio](fo4_radio.md)); PlayMusic not built |
| 20 | AddAchievement, SetSecuritronExpression, setRumble, PCB, ForceTerminalBack | Achievements, face screens, controller rumble, cell buffers, terminal menus (204 sites) | Tier 3 |

## <a id="built"></a>Built

Rows live in `constants_falloutnv.FALLOUT_COMMAND_ROWS` (FO3/FNV spellings)
and `command_rows.COMMAND_ROWS` (shared). All are vanilla natives that both
Fallout 4 and Skyrim declare, so the Skyrim target gets them too. Markers fall
from 2,156 to 1,276; the casino-style dropped `&&` term from 82 lines (57
scripts) to 45 (37).

| FNV | Papyrus | Notes |
|---|---|---|
| <a id="killactor"></a>KillActor | `Actor.Kill(killer)` | Kill's long name; same row as `kill`. With a limb, [the limb bursts too](fo4_pipeline.md#kill-limb) |
| ResurrectActor | `Actor.Resurrect()` | Same row as `resurrect` |
| <a id="setplayerteammate"></a>SetPlayerTeammate *n* | `Actor.SetPlayerTeammate(n, false)` | Default 1. `abCanDoFavor` is off: FO3 and FNV have no command mode, and with it on, activating the teammate entered FO4's command mode instead of dialogue (Li's escort package, MQ05). Vanilla FO4 passes false for every non-companion teammate (MQ104 Nick, BoS303 Ingram, the DLC03 spokesman, CryoCorpse, hacked turrets); only `FollowersScript` companions and Danse pass true. FNV's wheel is [G13](fo4_plan_closing_drift.md#g13), not command mode |
| <a id="moves"></a>MoveToMarkerWithFade, MoveToFade | `MoveTo(marker)` | The MoveTo handler. FNV fades only the player's screen; the move itself is the same |
| IsImagespaceActive | `0` | Only waited on the fade above, which no longer plays |
| <a id="entertrigger"></a>*trigger*.EnterTrigger *actor* | `(trigger as <its script>).OnTriggerEnter(actor)` | Only when the trigger's script authors `OnTriggerEnter` and no `OnTrigger`. On Fallout 4 an `OnTrigger` body becomes a loop that runs until a leave event, which a forced entry never sends. The other 5 sites stay markers |
| <a id="casino"></a>GetCasinoWinningsLevel | `0` | No casino game ran in the converted build then, so no comp was owed. The guard read `If 0 == 1 && SmallFry == 0`. That stopgap stays for other targets; on Fallout 4 the casino work replaced it with the casino's `GetLevel()` ([records](fo4_casino_plan.md#records-built)) |
| <a id="permanent-av"></a>GetPermanentActorValue, GetPermAV | the AV handler's base read | S.P.E.C.I.A.L. reads through [`TES4Polyfill.PermanentStat`](fo4_pipeline.md#permanent-stats), without clothes and chems |
| AddFormToFormList *list* *form* | `list.AddForm(form)` | |
| OpenTeammateContainer | `Actor.OpenInventory(True)` | On the speaker in a topic info |
| RemoveFromAllFactions | `Actor.RemoveFromAllFactions()` | |
| DamageObject, `do` | `DamageObject(n)` | `do` is DamageObject's short name |
| SendTrespassAlarm *actor* | `Actor.SendTrespassAlarm(actor)` | |
| ResetQuest *quest* | `Quest.Reset()` | |
| IsWeaponInList *list* | `(list.HasForm(actor.GetEquippedWeapon()) as Int)` | Bare-handed reads None, which no list holds |
| GetIsAlerted | `Actor.IsAlerted()` | |

EnterTrigger needed the source's trigger blocks: `cross_ref` now records the
blocks each script authors (`trigger_blocks`, from `authored_trigger_blocks`),
and `record_script_edid` gives a record's script EditorID (placed refs fall
back to their base), which `get_record_script_type` now uses too.

KillActor exposed one older bug: assigning `Self` to an `Actor` variable
emitted `Self as Actor`, which Fallout 4's compiler rejects from a script that
extends ObjectReference. `ScriptConverter._cast` now uses `self_as_actor()`
(`(Self as ObjectReference) as Actor`), which also fixed `GenericKillSCRIPT`.

Checked on the full corpus (scratch output, not `temp/fo4_scripts`):

- **Compile** (`tools/script/compile_papyrus.py`): 16 of 17,482
  scripts fail, down from 17. All 16 are older error kinds (native-only events,
  an Enchantment cast).
- **Blast radius:** 445 scripts change. Every changed line is one of the calls
  above, the property retype that goes with it (`Actor Property linkedRef`,
  `GetLinkedRef() as Actor`), a folded `0` guard, or the `extends Actor` that
  bare KillActor gives `DeadNCRSoldierScript` and
  `CrimsonCaravanTraderBrahminScript`. No record carries either script.

Tests: `tests/test_script_markers_falloutnv.py`.

### <a id="removealltypeditems"></a>RemoveAllTypedItems (Fallout 4 only)

`[from.]RemoveAllTypedItems <to> [keepOwner] [silent] [type] [except]` moves
every item of one form type from the caller to `<to>` (none: destroyed),
except the items in a FormList. The third argument suppresses the
"item added" message (the GECK wiki); it is not a quest-item flag: the player keeps
[quest items](fo4_pipeline.md#quest-items) whatever it says. With no
type code FNV moves everything: the Fort strips the player with
`player.RemoveAllTypedItems FortPlayerEquipmentContainerRef` and gives it back
the same way.

The type codes are FNV's form types (`kFormType` in xNVSE's `GameForms.h`):
24 armor, 25 book, 26 clothing, 31 misc, 40 weapon, 41 ammo, 46 key,
47 ingestible, 49 note, 103 weapon mod. Of FNV's 273 live lines, 113 pass 40,
63 no type, 37 pass 47, and 15 each pass 24, 26, 31 and 41 (the Arcade gear
swap). FNV
has no clothing records, so 26 moved nothing there and its list here is empty.

Vanilla Fallout 4 Papyrus cannot walk an inventory by type, but `RemoveItem`
takes a FormList and moves every listed item with a count of -1. So:

- `script_convert` (`commands_falloutnv.remove_all_typed_items`) emits
  `TES4Polyfill.RemoveAllTypedItems(from, to, keepOwner, silent, code,
  TES4ItemType<code>, except)`. `ITEM_TYPE_LISTS` in `constants_falloutnv`
  names each code's FormList property. A type code that is not a literal
  inventory code stays a `;NE:` note. Skyrim keeps the old line: it has no
  type lists.
- The Fallout 4 build (`spike.items.Items.type_list`) binds that property
  while filling script properties and writes the list at the end of the build
  (`write_type_lists`, from `build_finish._lists`). The list holds the FO4 form
  made for every FNV item of that type (`items.made`), plus shared stand-ins.
  Its FormID is `derive_formid('FLST', 'TES4ItemType<code>')`, the same scheme
  as the weapon animation lists. Only lists a script names are written.
- The polyfill (`static_scripts/fallout4/overrides/TES4Polyfill.psc`) counts
  the exception items first, moves the type list (`RemoveItem(list, -1,
  silent, to)`, or `RemoveAllItems(to, keepOwner)` for type 0), then moves back
  only what it took of each exception (`AddItem` when there is no target).

Drift from FNV: ownership is kept only for type 0, because Fallout 4's
`RemoveItem` has no ownership flag. Items the build never made (none can be
in an inventory) are not in a list.

Checked on a scratch reconversion: all 273 sites in 36 scripts now call the
polyfill and no RemoveAllTypedItems marker is left. The Fallout 4 compile
gate still fails the same 16 of 17,482 scripts, all older error kinds.

Tests: `tests/test_script_markers_falloutnv.py`,
`tests/test_fo4_items_audit.py`.

### <a id="getanimaction"></a>GetAnimAction (Fallout 4 only)

FNV's `GetAnimAction` reads what special action an actor is animating: -1
none, 0 equip, 1 unequip, 2 attack, 3 to 6 attack follow-through and throws, 7
block, 8 stagger, 9 reload, 10 dodge, 11 and 12 waiting for an animation, 13 an
idle a script plays. The list is xNVSE's (`GameProcess.h`); the GECK wiki's own
list has no 6 for the throw's release, so it is one off from there to 9, and it
says it is wrong in places. All 5 FalloutNV.esm scripts use it to ask "is this
actor attacking":
- **Nightkin.** `CrNightkinSCRIPT` and `CrNightkinCloakUntilFireScript` test
  `== 2`. `CrNightkinGunScript` tests `>= 2 && <= 6`, and in its `ElseIf`
  `< 2 || > 6`. The nightkin decloak while attacking.
- **Lily.** `LilyScript` tests `== 2` and drops her Stealth Boy.
- **Pew Pew.** `WeapPewPewScript` tests `Owner.GetAnimAction == 2` and fires
  a second shot.

The read used to be an inert 0 that dropped out of its `&&`. So the nightkin
decloaked on every poll, and the gun nightkin toggled every pass (the
[creatures spike](fo4_spikes.md#spike-4-creatures)).

Fallout 4 has no anim-action read, but an actor's behavior graph sends attack
events a script can register for. In a play log (2026-10-31) the player sent
`attackState`, `WeaponFire` and `attackStop`, and nightkin sent `HitFrame`,
`weaponDraw` and `attackStop`. So on Fallout 4:
- **The read.** `anim_action_falloutnv.anim_action` turns the call into
  `TES4_AnimAction(<actor>)`, with the implicit actor resolved as for any
  reference call.
- **The helper.** `anim_action_falloutnv.listen` writes `TES4_AnimAction`
  into the script and its lines into the script's `OnAnimationEvent`, beside
  an OnFire body if there is one.
  - It registers on the actor for the starts `weaponFire`, `HitFrame` and
    `weaponSwing`, and for the ends `attackStop`, `AttackEnd` and
    `readyState`. It registers again whenever the actor or its 3D load state
    changes.
  - It reads 2 from a start until an end, or until 2 s after the last start
    when no end comes, else -1. Each shot of a held trigger is a new start,
    so a minigun keeps reading 2.
  - An attack that starts and stops between two reads still reads 2 for
    one pass: 0.1 s from the first read that sees it. So a script polling
    every 0.5 s doesn't miss a melee swing, and a condition that reads it
    twice (the gun nightkin's `>= 2 && <= 6`) gets the same answer both times.

<a id="attack-event-order"></a>**Which events start and end an attack
(changed 2026-11-01).** The first set also counted `attackState`,
`attackStart` and `rangedAttackStart` as starts, and ended only on
`attackStop` and `AttackEnd`. On the 13:25 build a gun nightkin then read as
attacking for good, so it never re-cloaked. Evidence, from `TES4TRACE|Anim`
lines in Papyrus logs:
- **A gun** (gun nightkin, 13:25 build): all 7 `WeaponFire` events were
  followed by `readyState`, 0.05 to 1.8 s later (median 0.12). There was
  1 `AttackEnd` against 16 `readyState`.
- **`attackState`** came in pairs, in and out of an attack, followed by
  `initiateStart`, so it marks no start.
- **Melee** (that nightkin unarmed, 2026-10-31 build): all 3 `HitFrame`
  events ended in `attackStop` 0.85 to 1.0 s later, with no `readyState`.
- **Vanilla:** no script registers for `attackState`, `attackStart`,
  `rangedAttackStart` or `attackStop`. Of the vanilla scripts that track
  attacks, 14 use `WeaponFire` and 3 use `weaponSwing`. The closest case,
  `AssaultronHeadModStealthScript`, drops its cloak on `weaponSwing` and
  re-cloaks 0.75 s later with no end event, so a timed end is vanilla's
  pattern too.

No log covers a flamer, a thrown weapon or a creature's natural attack. For
those, the 2 s end applies when no end event comes.

<a id="anim-block-idle"></a>**Block and script-played idles
([#425](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/425)).** A script that
asks only about other actions hears no events: its `TES4_AnimAction` is
`TES4Polyfill.AnimAction`.
- **7, block.** The graph variable `IsBlocking`, which the engine's own block
  test reads (`0xCA6820`, variable 12). YUP's boxing gloves, boxing tape and
  cattle prod test it in 9 scripts and YUPDate in 5, to cut a blocked hit's
  Fatigue damage to a tenth. They are hit effects, which end before the test
  runs, so registering for events logged 6 errors a hit and answered -1.
- **13, an idle a script plays.** Lonesome Road's tunnelers test it in 10
  scripts: play Burrow or Emerge, go on once the action is 13, else play it
  again. Read as -1, a burrowing tunneler stayed restrained and immune, and
  an emerging one invisible. In a plugin whose scripts test for 13, each
  `PlayIdle` puts its clip's length (from the FNV `.kf`) on the
  [shared animation record](fo4_plan_closing_drift.md#g16), and 13 is read until
  it ends. It is recorded whether or not Fallout 4 could play the idle, so a
  tunneler whose graph refuses it moves on without the animation.

Drift from FNV: stagger, reload and the other actions read -1. Point Lookout's
`DLC04ManBaseFloorHoleSCRIPT` is the one game script that asks (9: the player
reloads as the floor breaks); it then takes its usual path.
Skyrim keeps the inert 0.

Tests: `tests/test_script_markers_falloutnv.py`.

### <a id="getfurnituremarkerid"></a>GetFurnitureMarkerID (Fallout 4 only)

FNV's command gives the kind of marker an actor uses on its furniture or bed, 0 for none. Scripts only ask `== 0`:
the doctors, before the idle they treat the player with, and YUP's Sarah Weintraub, before she changes back into her
jumpsuit. So it reads as `GetSitState() + GetSleepState()`, which is 0 only on no furniture. Until
[#949](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/949) the test was `If false`: Julie Farkas, and with YUP every
doctor in New Vegas, stood still while treating the player. The two `== 26` lines in Nelson's hostage scripts are
statements without an `if` and do nothing in FNV either.

### <a id="setpcsleephours"></a>SetPCSleepHours (Fallout 4 only)

FO3/FNV's command sets the player's hours to sleep and marks them as sleeping (Fallout3.exe 0x529380). The engine
then runs an hour at a time (FNV 0x0094DF80): the clock, all AI, effects and healing, and after the last hour the
player's health and limbs are restored, except in Hardcore.

`TES4Polyfill.SleepHours` does the same through `F3NV_Extender.PassHours`, which on the game's own thread calls two
engine functions: the wait menu's loop without the menu (0xD54EE0, what the `PassTime` console command calls; no
autosave), then the one a Fallout 4 bed heals with (0xC63870), off where Survival's rules forbid it.

**Papyrus's own `Game.PassTime` can't be used:** it passes 100 hours whatever it is given. The native queues the number,
and the code that takes it off the queue calls the loop with a fixed 0x64 (0xC4FB46). In game, `Game.PassTime(3)` at
10:00 gave 14:00, 100 hours on. Base game scripts carry it only commented out. Until [#955](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/955) the command was dropped:
the barge to the Fort and back took no time (3 hours each way), nor did the night before Kimball's speech (1) or,
with YUP, the one with Benny (8).

0 cuts a rest short in the source. Only Fallout 3's Oasis does that, as it turns hostile; here the rest runs on.

### <a id="effect-shaders"></a>Effect shader properties (Fallout 4 only)

The build writes no FNV effect shader (EFSH) record. Fallout 4's EFSH (form
version 106) has no particle shader, and FNV's effect textures (`Effects\FX*`)
don't ship. So every converted `EffectShader` property was empty. In FNV's
scripts, 38 properties in 29 scripts name 15 shaders, through 61 `Play` and
`Stop` calls. A call on an empty property fails. `CrNightkinGunScript` plays
`NightkinCloakFXShader` before re-adding `StealthBoyInvisibilitySpell`, so a
gun nightkin that uncloaked to fire never cloaked again
([creatures spike](fo4_spikes.md#spike-4-creatures)).

`fo4_import/data/effect_shaders.json` names the Fallout4.esm shader each FNV
shader plays as. `spike.effect_shaders` resolves it when the attach step fills
an `EffectShader` property, matching the property's name to FNV's shader
ignoring case. A shader the table leaves out stays empty and is counted
(`EffectShader not mapped`).

| FNV shaders | Fallout 4 shader |
|---|---|
| `NightkinCloakFXShader` | `StealthBoyInvisibilityEffect` (vanilla's stealth boy) |
| `PulseDisableFXShader`, `DLC03TeslaFXShader`, `MQ11FFDisableFXShader`, `MQ11ff1` | `ShockDamageFXS` |
| `LaserCritGlowFXShader`, `effectLaserDisintegration` | `CritLaserFXS` |
| `AlienCritGlowFXShader`, `effectAlienDisintegration`, `MQ11ff2` | `CritAlienFXS` |
| `GooShader01`/`02`, `PlasmaGooification*`, `effectAtomization` | `CritPlasmaFXS` |
| `Flames01` / `SmokeFlameBurn` | `FireFXS` / `CritFireCharFXS` |
| `Smoke01`, `Smoke02pulse`, `PuffOfSmoke*`, `MQ11ff3` | `RobotFireFXS` |
| `GlowingOneFXShader`, `DLC03GhoulFXShader` | `LegendaryRadiationFXS01` |
| `NukeAtomShader` | `RadDamageFXS` |
| `fxSearchAndMark`, `fxSpotterShader`, `fxCateye`, `LifeDetected` | `DetectLifeFXS` |

All 15 shaders the scripts name now resolve. Five of FNV's 35 have no entry,
and no script names them: `VTSFadeOut`, `HaroldLiniment`, `HaroldSap`,
`effectReflect` and `effectAbsorb`.

<a id="shader-routes"></a>**Routes for unlisted shaders (2026-11-26, not
played).** The table names only vanilla's shaders, so a mod's own, and the
DLCs' (Fallout3.esm's scripts name `HaroldLiniment`/`HaroldSap`, Anchorage's
seven, Point Lookout's two), stayed empty. A shader the table leaves out
is now routed (counted `EffectShader route (<route>)`; only a name no EFSH
has, or an export with nothing listed, stays empty):
- **stealth**: a shader a script plays (`PMS` / `PlayMagicShaderVisuals`)
  in the same branch (between two `if`/`elseif`/`else`/`endif`/`begin`/`end`
  lines) that adds or removes a spell with an effect on Invisibility or
  Chameleon (FNV actor values 48, 49) plays as `StealthBoyInvisibilityEffect`.
  Scripts read: SCPT sources, INFO result scripts, PACK event scripts.
  No EFSH field marks a stealth shader: the nightkin cloak is a faint
  membrane (fill alpha 0.2, particles off), Anchorage's
  `DLC02StealthShader` a short energy-ring burst with no membrane, both
  black or blue. What they share is how scripts play them, around
  `StealthBoyInvisibilitySpell` (Chameleon). The census marks exactly
  those two (FNV's 5 nightkin scripts, Anchorage's
  `DLC02ArmorStealthWastelandScript`). The Dragoon scripts also change the
  stealth spell, but play `DLC02DeRezDeathShader` in their death branch,
  so DeRez is not marked; neither is Vault 106's `PuffOfSmokeVanish`.
- else a *listed* shader's (the export's, its masters' too), one not playing
  as the stealth boy (invisibility is not a look): the same particle texture
  (ICO2), else fill texture (ICON), else any; the nearest in fill and edge
  color, ties to the one with the same No Membrane / No Particle flags. A
  first version matched those flags before color and sent FNV's green
  `HaroldLiniment` to the stealth boy (the nightkin cloak is also
  membrane-only); color first sends it, in every game, to `RadDamageFXS`.

| Unlisted (census) | Route | FO4 shader |
|---|---|---|
| `HaroldSap`, `VTSFadeOut` | particle texture of `GooShader01`/`02` | `CritPlasmaFXS` |
| `HaroldLiniment` | color of `NukeAtomShader` | `RadDamageFXS` |
| `effectAbsorb`, `effectReflect` (all black) | color of `LifeDetected` | `DetectLifeFXS` |
| Anchorage `DLC02PulseShockShader`, `DLC02ShockSwordHitFXShader` | particle texture of `PulseDisableFXShader` | `ShockDamageFXS` |
| Anchorage `DLC02DeRez*` (6, blue) | color of `effectAtomization` | `CritPlasmaFXS` |
| Anchorage `DLC02DeRezDeathShaderRed` / `DLC02DeRezItemShader` | color | `CritLaserFXS` / `FireFXS` |
| Anchorage `DLC02StealthShader` | stealth | `StealthBoyInvisibilityEffect` |
| Point Lookout `DLC04GhoulFXShader` / `DLC04GhoulVanish` | particle texture of `Flames01` / `PuffOfSmoke` | `FireFXS` / `RobotFireFXS` |

Blast radius of the stealth route: one shader changes, Anchorage's
`DLC02StealthShader` (was `CritPlasmaFXS` by color, a crit glow on a
cloaked player); every other routed shader keeps its pick. No table entry
was needed.

Drift from FNV: each plays FO4's look, not FNV's, so for example the nightkin
shimmer is the stealth boy's. The table is data, so a profile can change any
entry.

Tests: `tests/test_fo4_effect_shaders.py`.

### <a id="setforcesneak"></a>SetForceSneak (Fallout 4 only)

`SetForceSneak 1` makes an actor sneak whatever its package says, until `0`; `GetForceSneak` reads the same switch.

| Plugin | Who |
|---|---|
| Fallout 3 | Big Town's Red, Shorty, Sticky and residents sneak along while the player teaches them to hide (4 scripts); the Unofficial Fallout 3 Patch (4) and Goodies (3) have copies |
| New Vegas, YUP | `REPCONSuperMutantNightkinSCRIPT` (1 out of combat, 0 in it) and `VNovacChupacabraNightkinSCRIPT` (0 in combat) |
| The Pitt | the package `DLC01FF007SlaveStage8` |
| Master Build | two sniper scripts |

Fallout 4 has the switch too, a flag of the actor (+0x130 bit 30), and its own script commands for it, which Papyrus
can't call. Each update outside combat (0xC648A0, 1.11.240) makes an actor sneak for that flag, for a sneaking
package or after a sneaking player it follows, and stand up otherwise. So `F3NV_Extender.ForceSneak` and `SneakForced`
(`sneak.cpp`) set and read the flag ([#945](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/945)).

Until then `1` was `Actor.StartSneaking()`, which the next update undid, `0` was left out, and `GetForceSneak` read
"is sneaking now": nobody stayed down, and the scripts that poll it started the crouch again on every pass. Without
the new `F3NV.dll` nobody sneaks.

Tests: `tests/test_script_markers_falloutnv.py`; play cases `zz_fo3_rules/22_forced_sneak` and
`zz_nv_mechanics/23_forced_sneak`, not run.

### <a id="dropped-terms"></a>Inert terms in `&&` chains

An inert comparison inside a chain drops out, which widens an `&&`
([policy](../commentary/script_convert.md#comparing-an-inert-operand)). This
made the nightkin decloak on every poll; GetAnimAction now has a real read
instead.

**Fail closed: tried and reverted (2026-10-31).** Reading such a term as
`false` whenever 0 fails its test (`== 2`, `== 1`) fixed some guards and
blocked others outright, on a scratch FNV reconversion of 26 scripts. A
guard that never fires can block a quest; one that fires early mostly
doesn't, so widening stays the default:
- **Fixed by it:** the giant mantis legs (`IsLimbGone` fired at once) and
  Cass's region barks (she said the Goodsprings line everywhere).
- **Blocked by it:**
  - Camp Golf's shooting range: 8 Misfits package fragments wait on
    `GetCurrentAIProcedure == 17`;
  - the Legion messenger (VEFR00/01, `IsPlayerInRegion vMapCanAttackPCHere`);
  - Victor at Boulder City (VES01b);
  - VMS07's `AndersSpokenTo`, Arcade's Caesar rant and two Racket lines
    (`GetTalkedToPC`).

Census on FalloutNV.esm (2026-10-31, before GetAnimAction): 45 lines in 37
scripts dropped a term from an `&&`:

| Function | Lines |
|---|---|
| `;NE: TODO:` (IsLimbGone, IsDLCInstalled, GetIsCreatureType) | 9 |
| GetCurrentAIProcedure | 8 |
| GetTalkedToPC | 6 |
| GetAnimAction | 5 |
| GetShouldAttack | 4 |
| IsPlayerInRegion | 3 |
| GetObjectiveDisplayed, IsPlayerMovingIntoNewSpace, GetFurnitureMarkerID, GetCurrentAIPackage | 2 each |
| GetObjectiveCompleted, IsHardcore | 1 each |

<a id="native-read-follow-ups"></a>**Follow-ups: native reads, one at a time.**
Each of these dropped out of a guard and needed its own Fallout 4 read. All
five are built 2026-11-06, not played:
- **GetCurrentAIProcedure** (8 lines): Camp Golf's shooting range started
  when any one Misfit arrived, not once all reach procedure 17
  ([AI procedure](fo4_pipeline.md#ai-procedure)).
- **IsPlayerInRegion** (3 lines, plus Cass's barks): the Legion
  messenger came anywhere outdoors, and Victor's Boulder City scene wasn't
  tied to Boulder City ([regions](fo4_regions.md#built)).
- **Cass's region barks** (`VCassTimerGeneralBarkScript`, 26 branches that dropped their region test, such as
  `bCassBarked == 0 && IsPlayerInRegion <region> == 1`): the first branch
  always passed, so she said the Goodsprings line wherever she was
  ([regions](fo4_regions.md#built)).
- **GetTalkedToPC** (6 lines): VMS07 set `AndersSpokenTo` on its first
  poll, Arcade's Caesar rant needed no talk with Caesar, and the Racket TIF
  checks passed ([AI procedure](fo4_pipeline.md#ai-procedure)).
- **IsLimbGone** (2 lines): the giant mantis marked each leg gone on its
  first pass ([AI procedure](fo4_pipeline.md#ai-procedure)).

<a id="creature-type"></a>**The last two, built 2026-11-06, not played** (the
`;NE: TODO:` row of the census above):
- **GetIsCreatureType** (3 lines: the boxing gloves and tape,
  `GetIsCreatureType 6 != 1`): their knockout hit robots too. It is now
  `<actor>.HasKeyword(FNV_CreatureType<type>)`, the keyword the build stamps
  on every converted creature for dialogue's type tests
  ([type tests](fo4_perks.md#type-tests)); the script property is filled
  with that keyword (`attach._type_keyword`). A creature in a DLC plugin
  carries the DLC's copy of the keyword, so a base-game script tests the
  base copy only.
- **IsDLCInstalled** (8 lines, the packs' `VDLCPackQuestSCRIPT`): every
  "installed" branch read 0, so the pack items were never marked given. It
  is now `Game.IsPluginInstalled("<name>.esm")`, the name with its spaces
  dropped ("Tribal Pack" is `TribalPack.esm`, as the packs build).

## <a id="not-built"></a>Not built

- **The rest** of tier 2 and 3 above. Each function's route (a Fallout 4
  native, remembered state, build data, or nothing to do) is in the
  [decision table](fo4_plan_script_functions.md#decision-table). On
  2026-11-23, 659 markers were left, 177 of them on functions with a
  Fallout 4 native ([audit](../audits/fo4_redo_audit_2026-11-23.md#natives)).
  Those native rows were built 2026-11-24 (f3nv-0.7): 659 → 510 markers
  ([phase 2](fo4_plan_script_functions.md#phases)).

## <a id="measuring"></a>Measuring again

Reconvert into a scratch folder and count with the census tool:

```bash
python -m script_convert.pipeline export/FalloutNV.esm -o <scratch> --target fallout4
python -m tools.audit.script_marker_census <scratch> export/FalloutNV.esm --json census.json
```
