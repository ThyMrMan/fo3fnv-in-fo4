# Background music: Fallout 3 / New Vegas against Fallout 4

How the game picks the music that plays, when it switches to combat music,
the death and success stingers, and what we convert. Our build is described in
[fo4_pipeline.md#music](../fork/fo4_pipeline.md#music); this page checks it
against both engines.

**Marks.** ✔ read in code or data. ◇ inferred. ▫ wiki only. `FalloutNV.exe`
1.4.0.525 (`references/fnv_decomp/src/`; setting names and defaults read from
the installed exe by `fnv_names --setting`), `Fallout4.exe` 1.11.240. No
Fallout 3 exe was read: FO3 rests on its data and on FNV's engine. Counts are
read from FalloutNV.esm, Fallout3.esm and Fallout4.esm. Settings are written
**plugin value (exe default)**.

## FNV / FO3

### Records

| Rule | Source | Mark |
|---|---|---|
| A **music type** (MUSC) is a file name under `Data\Music` and a dB. A name ending in `\` is a folder: the engine plays a random file from it | `BGSMusicType::InitItem` 0x591410 (`bgsmusictype.cpp:59–87`) | ✔ |
| A **media set** (MSET) has a type: battle (one loop, intro and outro sounds), location (low, mid, high stems for day and night, each with a boundary %), dungeon (battle, explore, suspense loops), incidental (random day and night sounds) | xEdit `wbDefinitionsFNV.pas:8126–8172`; `MediaSet::Update` 0x597990 (`mediaset.cpp:68`) | ✔ |
| A **media location controller** (ALOC) lists media sets by the player's standing with its faction (RNAM): neutral HNAM, ally ZNAM, friend XNAM, enemy YNAM; location sets LNAM; battle sets GNAM | `MediaLocationController::Load` 0x5963d0 (`medialocationcontroller.cpp:110–202`) | ✔ |
| An **audio marker** (REFR of 0x23 with MMRK) names a controller (CNAM) over a radius (XRDS) | FalloutNV.esm | ✔ |
| A cell has a music type (XCMO), a worldspace a music type (ZNAM), a region's sound data an incidental set (RDSI) and battle sets (RDSB) | xEdit `wbDefinitionsFNV.pas:4141, 8985, 7861–7865` | ✔ |
| The default objects name the music: Default Music `DefaultExplore`, Battle `DefaultBattle`, Death `DefaultDeath`, Success and Level Up both `DefaultSuccess` (DOBJ DATA slots 9–13) | FalloutNV.esm and Fallout3.esm, the same five ids | ✔ |

Census ✔:

| | FalloutNV.esm | Fallout3.esm |
|---|---|---|
| MUSC | 20 | 31 |
| ALOC / MSET | 89 / 140 (32 battle, 81 location, 23 dungeon, 4 incidental) | none |
| Audio markers | 572, all with a controller and a radius | none |
| Interiors with XCMO | 283 of 388: 1NoMusic 157, DefaultDungeon 63, DefaultPublic 26, DefaultExplore 23, DefaultBase 9, TenpennyLobbyMusic 4, TranquilityLaneLP 1 | 340 of 421: DefaultDungeon 174, 1NoMusic 103, DefaultPublic 34, DefaultBase 20, TranquilityLaneLP 7, DefaultBattle 1, DefaultExplore 1 |
| Exteriors with XCMO | 14 (DefaultExplore 12, 1NoMusic 2) | 107 (TranquilityLaneLP 97, DefaultPublic 4, DefaultBase 4, 2 others) |
| Worldspaces with ZNAM | 3 of 14 (the Freeside worlds: Freeside01) | 8 of 32 (DefaultBase 4, DefaultPublic, DefaultDungeon, TranquilityLaneLP) |
| Region music | RDSI 11, RDSB 44, RDMO 0 | RDMO 0 |

**The folders.** FO3 ships `Data\Music\Base, Battle (7 files), Dungeon (5),
Explore (7), Public (5), Special (Death, Success, ExitTheVault, MainTitle)` ✔.
FNV ships none of the default folders, and no `special\death.mp3` or
`success.mp3`; its music is `BTTL, DNGN, LOC, SCR, Special` for the media
sets ✔ (install and our export). So FNV's default music types play nothing ◇
(the engine warns "File does not exist" and skips, `falloutaudiomedia.cpp:943`).

### How FNV picks the music (every frame, `UpdateMediaLocation` 0x82fb70)

| Rule | Source | Mark |
|---|---|---|
| Order: a set already running (a script's or a region's battle set) first; else the player's nearest audio marker's controller; else the current region's sound data: its battle set in combat, its incidental set otherwise | `falloutaudiomedia.cpp:753–783` | ✔ code, ◇ that `FUN_009611e0(7)` is the region's sound data |
| Inside the marker's radius, a controller with none of its faction perceived plays the list its NAM1 low bits name (4 = location sets, on 85 of 89); with one perceived it plays the list of the faction's reaction to the player, and **enemy if that member is hostile** | `medialocationcontroller.cpp:267–377` | ✔ |
| A list plays a random member (1 in 5 each step), then moves it to the back | `GetMediaSetFromList` 0x595560 | ✔ |
| The music restarts when day/night, the faction reaction or faction presence changes | `medialocationcontroller.cpp:306–328` | ✔ |
| **Day** is from the midpoint of the climate's sunrise to the midpoint of its sunset when NAM1 bit 0x40 is set (all 89 controllers), else NAM5 to NAM6 (64 and 255, ◇ hours × 24/256) | `IsWithinRange` 0x595d30, bit test 0x595e80 | ✔ |
| So in the Mojave (sunrise 6:00–8:00, sunset 18:00–20:00) day music runs **7:00–19:00** | FalloutNV.esm CLMT TNAM | ✔ |
| The controller measures (XY distance ÷ radius)², 1000 outside the radius; a location set plays the stem of the smallest enabled boundary still over 100 × that; boundaries mostly 100 / 66.6 / 33.3 (KNAM 66.6 on 33, LNAM 33.3 on 45 of 81) | `medialocationcontroller.cpp:272–279`; MSET JNAM–ONAM | ✔ distance and data, ◇ the stem rule (from [fo4_pipeline.md#music](../fork/fo4_pipeline.md#music), not reread) |
| A dungeon set plays its battle loop in combat, else suspense or explore ◇ (which test picks suspense is unread). Loudness (NAM8): battle sets -10 dB (all 32), dungeon sets with an intro -2.5 (8), the rest mostly -6 | `mediaset.cpp:1003–1029`; MSET | ✔ / ◇ |
| Settings in MSET: battle sets wait 1 s, loop fade-out 3 s, recovery 10 s (all 32); location sets min time on 6 s, crossfade overlap 15 s, layer crossfade 9 s (66) or 6 s (15) | MSET DNAM/ENAM/FNAM | ✔ data, ▫ labels (xEdit) |

### Combat music (`UpdateCombatMusic` 0x992d90, `combatmanager.cpp:1027–1159`)

| Rule | Source | Mark |
|---|---|---|
| Checked every fCombatMusicUpdateTime (value unread ◇) and not while loading | `combatmanager.cpp:1031–1037` | ✔ |
| **Targeted**: a combat group that has the player as a target, seen within fCombatDetectionLostTime **15**, starts it when player strength ÷ the visible members' strength < fCombatMusicPlayerTargetedThreatRatio **100 (2)**; once playing, being targeted keeps it | `:1053–1092` | ✔ |
| **Nearby fight**: another group fighting within fCombatMusicNearCombatInnerRadius **500 (2500)** starts it when a member is visible and player strength × fCombatMusicPlayerNearStrengthMult (◇ value) < the groups' strength; it keeps playing within fCombatMusicNearCombatOuterRadius **2000 (3500)** | `:1094–1131` | ✔ |
| It stops fCombatMusicStopTime **3 (5)** s after the last reason ends | `:1149–1159` | ✔ |
| Also: fCombatMusicGroupThreatRatioMin 0.5, Max **4 (2)**, PlayerCombatStrengthCap 35000 | FalloutNV.esm GMST, exe | ✔ values, ◇ use |
| What plays: inside a marker, a random **battle set of the controller** (GNAM, on 65 of 89) unless a dungeon or battle set already runs; else the **region's battle set** (RDSB). The default object `DefaultBattle` is not read on this path | `medialocationcontroller.cpp:380–391`; `falloutaudiomedia.cpp:771–776` | ✔ / ◇ no other reader searched |
| FO3 has no controllers, sets or region battle sets: its combat music can only be `DefaultBattle` (the `Battle` folder): the play-music core's battle mode plays DOBJ 10 (Fallout3.exe 1.7.0.4 0x8e2969). **Cell music**: `GetMusicType` 0x745460 reads the cell's XCMO (interior or exterior), else for an exterior the worldspace's ZNAM (0x7cb760, no parent walk); a null type plays DOBJ 9 Default Music (0x8e10b0). A battle file ends in the one of its name under `Battle\Finale` (0x8e1010 of the Steam GOTY exe). The Wasteland has no ZNAM, so its exteriors without XCMO play the default music | Fallout3.esm; Fallout3.exe | ✔ code; ◇ the trigger for battle mode |

### Stingers and scripts

| Rule | Source | Mark |
|---|---|---|
| `PlayMusic <MUSC>` plays one random entry of it now | handler 0x5c24b0 (`tesscriptfunctions.cpp:519–527`, misnamed there) | ✔ code, ◇ that it is PlayMusic's |
| Scripts use only PlayMusic: 22 calls in the two masters (FO3 18, FNV 4), among them `1NoMusic` 2, `DefaultBattle` 2, `DefaultExplore`, `Tension`, the endgame slides; no StreamMusic or SetMusicType | FalloutNV.esm, Fallout3.esm scripts | ✔ |
| `PlayMusic 1NoMusic` does nothing: the record names no file, and a type without one leaves the music as it is | FalloutNV.exe, the handler's play call | ✔ |
| Death and success play the default objects (`special\death.mp3`, `special\success.mp3`); FO3 ships both, FNV ships neither as music | DOBJ; installs | ✔ data. **FO3 never reads DOBJ 11–13** (all 27 callers of the getter 0x5983c0 read other slots): it stops the music on the player's death and plays **SOUN `MUSDeath`** (0x7e5d59–0x7e5d89), and plays **SOUN `MUSSuccess`** from the level-up menu (0x93cdd0) ✔; no success sound on quest completion was found |

## FO4

| Rule | Source | Mark |
|---|---|---|
| A music type (MUSC): flags (Plays One Selection 0x01, Abrupt 0x02, Cycle Tracks 0x04, Ducks 0x20, Doesn't Queue 0x40), priority, ducking, fade, tracks (MUST) | xEdit `wbDefinitionsFO4.pas:8665–8684` | ✔ |
| A track (MUST): single file (506), palette (38) or silence (8); duration on 46; conditions | `:8795–8817`; Fallout4.esm 552 MUST | ✔ |
| Several music types play as a stack; **the lowest priority number wins**: death 2, success 2, stingers 5, combat 5–8, public 70, dungeon 80–85, explore 80–90 | Fallout4.esm, 111 MUSC | ✔ data, ◇ rule |
| Place music: interior XCMO on 281 of 1,195 interiors (MUSDungeonA 103, B 67, C 54, MUSzPublic 35); WRLD ZNAM on 4 (Commonwealth MUSzExplore); region RDMO on 14 | Fallout4.esm | ✔ |
| **Combat music is one global type**, the default object at slot 8 (`SMTB`, MUSzCombat: priority 8, ducking 100, fade 20 s, cycle + duck, 16 tracks) | getter 0x828fa0 returns default object 8; Fallout4.esm DOBJ DNAM order | ✔ |
| The same check as FNV's, under the same setting names: 0xed34e0 reads fCombatMusicUpdateTime **1** and fCombatMusicStopTime **5**; 0xed3640 reads TargetedThreatRatio **15 (2)**, inner **2500**, outer **3500** | xrefs 0xed353a, 0xed35b3, 0xed3796, 0xed37e5, 0xed37c7 | ✔ reads, ◇ same logic |
| On start it posts MUSzCombat with 0 (add), on stop (after StopTime) with 1 (remove, after its finale), as the combat data clears with 2 (remove at once), through 0x1deecd0 to the handler 0x1def120; a save made in a fight adds it again as it loads | 0xed357c–0xed3625, 0xed48ed, 0xed471f | ✔ |
| The types under way are a heap at 0x3dd9a08 ordered by priority byte (type +0x2C); its first one plays | 0x1def9c0, 0x1def410 | ✔ |
| A region's sound entry with the override flag silences those of lower-priority regions in the cell, sounds and music | [zones](../fork/fo4_pipeline.md#music-zones) | ✔ data |
| A place's own combat music is a script adding a combat type of priority 5–7 (MUSzCombatHigh, MassFusion, Inst307, Boss, BossLegendary) | Fallout4.esm MUSC | ✔ data, ◇ scripts |
| Death music: default object 9 (`SMTD`, MUSSpecialDeath, priority 2), posted with 0 when the dying actor is the player ◇ | getter 0x828fc0, caller 0xd4d136 | ✔ / ◇ |
| Location discovery checks whether the current music is the combat type before its sound | 0x9ec2a7 | ✔ code, ◇ purpose |
| No default object for success; MUSSpecialSuccess and MUSQuestComplete* are played by quests ◇ | Fallout4.esm | ✔ / ◇ |
| Scripts: `MusicType.Add()` / `Remove()` | our polyfill uses Add | ◇ wiki not read |

## Ours

`fo4_import/spike/music.py`, `exterior.py`, `exterior_spaces.py` ✔ code:

| What | Ours | Against FNV / FO3 |
|---|---|---|
| Audio markers | a music region per boundary (16-gon), music type per controller under `GetFactionCombatReaction` | the faction member must be perceived in FNV; ours tests the reaction only (`Music.standing`) |
| Markers scripts switch | an XMarker each, and a quest that adds the nearest enabled one's music ([built](../fork/fo4_pipeline.md#music-switches)) | tested every 2 s, FNV every frame |
| Day / night tracks | `GetCurrentTime` 7–19 (`music.DAY`) | the Mojave's hours in every climate |
| Combat | a battle type per controller, region and default, started by `F3NV.dll` for the place playing ([battle music](../fork/fo4_pipeline.md#battle-music)) | chosen once a fight, where FNV looks again as the player moves |
| Combat settings | FNV's fCombatMusic* values (`combat_feel.py`) | alike |
| Interior XCMO | marker's outer stem, else the MUSC's file or its folder's files in turn | alike |
| Exterior XCMO, WRLD ZNAM | the worldspace's own, else the default music; exterior XCMO not written | FO3's 107 exterior cells with music of their own (mostly Tranquility Lane) have their worldspace's |
| Channels | stereo, 48 kHz ([files](../fork/fo4_pipeline.md#music-files)) | alike |
| Incidental sets (RDSI) | region sounds where no zone plays (`exterior_spaces.py:111–120`) | built, not played |
| PlayMusic | the MUSC's files as one type (one selection, priority 50, `music.py:159–171`), `.Add()` (`TES4Polyfill.psc:949`) | alike |
| Death, success | not converted: FO4's death plays; no success | FO3 ships its own Death and Success |

## What still differs

1. **Faction music plays by reaction alone;** FNV needs a member of the
   faction perceived. No track condition tests one being near ◇.
2. **Death and level-up sounds are FO4's.** FO3 plays the sound `MUSDeath` on the
   player's death and `MUSSuccess` from the level-up menu; FNV ships neither.
   Lever: default object 9 (death music), read once, at 0xd4d136.
3. **A fight keeps the battle music it started with,** wherever it moves to.
4. **FO3's exterior cells with music of their own** play their worldspace's.
