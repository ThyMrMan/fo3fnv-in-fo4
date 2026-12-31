# FNV radio on Fallout 4 (built 2026-10-21/22)

**Code:** `fo4_import/spike/radio.py`, `radio_program.py`; `script_convert/static_scripts/fallout4/F3NV_Radio*.psc`.

FNV's radio stations (Radio New Vegas, Mojave Music Radio, Black
Mountain, the casino and Tops lounges) as Fallout 4 radio: stations in the
Pip-Boy's radio list, and FNV's placed radios (Trudy's in the Prospector
Saloon, which she asks the player to fix) playing them.

## <a id="fnv"></a>How FNV does it (measured in the FalloutNV.esm export)

- **A station is a talking activator** (TACT) flagged as a radio station,
  placed once: the transmitter (`vCountryRadio` "Mojave Music Radio",
  `vCasinoUltraLuxeRadio` ...; 87 TACT in all, most of them not radios). Its
  voice type (VNAM) voices the station's spoken lines.
- **What it plays is dialogue.** The station's quest (`RadioNewVegas`,
  `vCountryRadioQuest` ...) holds radio-type lines (INFO dialog type 7) on
  the shared radio topic; the engine plays a line whose conditions pass on
  the transmitter. 505 radio lines in FNV: Radio New Vegas 216 (Mr. New
  Vegas's news, which follows quest progress, and songs), Black Mountain
  186, the lounges 6 to 33 each.
- **A song is a line naming it** (`{Song 15 Blue Moon}`) whose response
  plays a sound record: the song file (`sound/songs/radionv`, 48 songs,
  38 MB of .ogg). The line's own recording is a short stub (12 KB). The
  export drops the response sound, so it is read from FalloutNV.esm.
  A song line's result script keeps a short play history in the station
  quest's variables (`iLastSong1..3`), which its conditions read so no song
  repeats at once.
- **A placed radio is an activator** whose radio-station field (RNAM, also
  dropped by the export) names the station; activating it toggles the
  station on. `GoodspringsRadio` (`GSRadioRef`, in the Prospector
  Saloon) is broken until the player fixes it (`GoodspringsRadioScript`,
  Trudy's lines in `VFreeformGoodsprings`).

## <a id="fo4"></a>How Fallout 4 does it (Fallout4.esm)

- **A transmitter** is a placed activator (`RadioTransmitter`,
  `RadioTransmitMarker`) whose reference carries XRDO: the frequency,
  the range, and a flag (`RadioInstitutePA`, `RadioTransmitMarker17`). The
  Pip-Boy lists the transmitters in range.
- **A receiver** is an activator with the radio flag (FNAM 0x10) and RADR
  (its sound model, frequency, volume, flags): `RadioDiamondCityReceiverOff`,
  `RadioSilverShroudReceiver`.
- **What plays** is dialogue too: a station quest whose scenes speak lines
  through the transmitter (Diamond City Radio). Vanilla picks the next
  song with scene phases (read in step 2, [below](#programming)).

## <a id="transmitters"></a>Step 1: transmitters (built 2026-10-21, played 2026-10-21)

`spike/radio.py`. FNV flags a station TACT Radio Station (0x20000), and
Non-Pipboy (0x10000000) when only its placed radios play it; Continuous
Broadcast is 0x40000000 (xEdit wbDefinitionsFNV). Its references' XRDO
(read from FalloutNV.esm, 0.3 s) is range radius, broadcast type (Radius,
Everywhere, Worldspace and Linked Interiors, Linked Interiors, Current
Cell), static percent and a position reference. FO4's XRDO is frequency,
min and max weak distance, and Ignores Distance Checks.

FNV's Pip-Boy stations and where they stand: Radio New Vegas and Mojave
Music Radio (`Vault11a`, an interior; Everywhere), NCR Emergency Radio
(Hoover Dam, Everywhere), Camp Guardian Radio (an interior; 5,000 around an
outside position reference, 50% static), Black Mountain Radio
(WastelandNV's persistent cell; 50,000, 5% static), the Chinese Radio
Beacon (another worldspace; 3,000). The other 13 placed stations are
Non-Pipboy (casino and Tops lounges, Hanlon's broadcast, ED-E's): step 3.

- **Base:** a copy of Fallout4.esm's `RadioTransmitter` (no model) named
  for the station, on FNV's FormID. Vanilla's stations share
  `RadioTransmitter` itself and take their Pip-Boy name some other way
  (likely their quest's alias, step 2); a base per station shows FNV's
  name without one.
- **Placement:** each Pip-Boy station reference in the built worldspace,
  or in an interior (the first worldspace built takes these), goes into
  the worldspace's persistent cell, persistent, at its position reference
  when it has one. Until 2026-11-20 one in a built interior was also
  written there, two records on one FormID (13 in the FO3 build); the
  interior no longer writes a reference the world took (`cell._scoped`).
- **XRDO:** frequency a free Pip-Boy slot, one per station in FormID
  order (`FREQUENCIES`). The Pip-Boy tunes only from
  `fPipboyRadioMinFrequency` 80 to `fPipboyRadioMaxFrequency` 110 (the
  exe's defaults; Fallout4.esm sets neither), and snaps within
  `fRadioStationFuzzyRange` 0.5. The slots are 80, 80.5, 81, 84, 84.5, 85,
  90, 93, 96, 101, 108.5, 109, 109.5 and 110, each at least 1.0 from every
  transmitter in Fallout4.esm and the DLCs (82-107.3; DLCCoast 83, 94,
  103.5; DLCRobot 103; DLCworkshop03 92; DLCNukaWorld 97, 106.5). The first
  build used FormID low 24 bits / 1000 (940-1,490). Those stations never
  listed, and their scenes cycled every line in about 20 ms, around 120
  line scripts a second, until the Papyrus VM stalled (lag spikes, a 30 s
  door, no Pip-Boy, slow saves). The base carries `F3NV_RadioStation`
  naming the frequency, which Papyrus cannot read from a transmitter
  (`GetRadioFrequency` is for receivers). A station with its own script
  (FO3's `AlienRadioBeacon`, Recon Craft Theta) carries that script's
  conversion too (`attach.vmad`). Until 2026-12-09 only `F3NV_RadioStation`
  was written, so `DLC05MZ1QuestScript`'s property typed as the beacon's
  script never bound and its OnTimer logged 25,129 GetDistance-on-None and
  6 Disable-on-None errors in one run ([D27](fo4_found_differences.md#d27)). Everywhere Ignores
  Distance Checks, as vanilla's global stations; a radius is weak from
  where FNV's static begins (radius x (1 - static %), 10 % when the station
  gives none) out to the radius. A Worldspace station (The Pitt's
  `DLC01AshurSpeakers`) heeds distance with a reach past any worldspace's
  corner; other worldspaces get it only if FO4 finds a way there through doors. The two distances are never
  equal ([FO4's signal](../reference/fallout_radio.md#fo4-signal)).
  Linked Interiors and Current Cell Only (FO3: the two Vault 101 PA
  references and the two HD house radios; FNV: two, Repcon's among them)
  are not placed in the worldspace: they stay in their own cell with a
  17,800 radius, the widest of Fallout4.esm's 16 interior transmitters that
  heed distance. Until 2026-12-04 they ignored distance like Everywhere, so
  the Vault 101 PA system played across the whole Capital Wasteland (the
  outside broadcast is its own reference, `MS16Vault101ExternalRadioREF`,
  25,000 around the vault door).
- Every other talking activator is still left out (counted).

<a id="transmitter-aliases"></a>**A station placed more than once (2026-12-16, not yet played).**
Fallout 4 lists a transmitter only while a running quest's alias holds it:
alias fill (0x14062bf70) and quest start (0x1402abad0) register it,
quest stop unregisters it (0x140bdb9d0). Until now only Host held a
station's first reference, so the others were never transmitters. Galaxy
News's first reference is `RadioGalaxyNewsRef02` (Everywhere, disabled
until MQ02's relay), so the enabled `RadioGalaxyNewsRef01` (80,000) was
never listed and GNR was heard nowhere before the relay (the 2026-12-16
`zz_fo3_world` run: `IsPlayerListening 81` 0 at 32,900). Now
`radio_program.transmitter_aliases` puts each reference of such a station
in its own alias after Host (2001 on), and `F3NV_RadioPlaylist` gets them
as `Transmitters`. A step plays only to receivers that hear its speaker
(0x140bdb190 collects them from the speaker's transmitter), so before a
run and each step `Speaker()` forces Host to the enabled transmitter
nearest the player; `Bind()` names the program on each (StartRadioConversation
and `SetNPCRadio 1 RadioGalaxyNewsRef01` found none before) and fills an
alias a save from before left empty.

*On a save from before (not yet played).* The aliases alone do not reach
such a save: TESQuest's LoadGame (0x14066ca40) writes the saved alias
slots and leaves a new alias empty, and only quest start fills it.
`ForceRefTo` registers a transmitter exactly as that fill does
(0x141116d50 → 0x14066feb0 → 0x14062bf70), so `Bind()` is enough once it
runs, but on the `zz_fo3_world` save GNR's playlist never ran it (no GNR
line in the log; the Pip-Boy stayed off 81 for 20 s), while Ashur's and
the PA's timers did. Why GNR's timer chain is gone there is not known.
So on every load `F3NV_NewGame.ReviveStations` calls
`F3NV_RadioPlaylist.Revive()` (Bind, and the restart timer started again)
on each running program in its `Stations` property: every program quest
the main plugin builds (`Radio.programs`; 10 in Fallout3.esm, 14 in
FalloutNV.esm). F3NV_NewGame's load hook is the one already proven on old
saves. A DLC's programs are not in the list; no DLC places a station more
than once.

Census of the exports: 5 stations are
placed more than once, 4 with a program: FO3's Galaxy News and Vault 101 PA
(the vault and MS16's copy), FNV's Repcon and Gomorrah; no DLC has its own.
A station placed once is written as before.

<a id="band"></a>**Past the band's top (2026-11-20, not yet played).** FO3 places 18
Pip-Boy stations; the 14 slots ran out at `MamaDolceRadioBeacon`, and the
last four by FormID got no frequency and were left out:
`MS16Vault101ExternalRadio`, `MS18RadioSignal`, `MS17AgathasRadio` and
`FFRadioSignal02`. MS16 Disables, and MS17 Enables, references that were
not built (the fifth FO3 sweep's None errors). Inside 80 to 110 no slot is left: the 14 are every
half step at least 1.0 from a vanilla transmitter. The band's top is a
game setting, and Fallout4.esm writes neither end. Vanilla's lowest
transmitter past 110 is at 117 (Fallout4.esm; 135, 140 and 200 in the
others), so the slots go on from 110.5 to 116 (12 more, `FREQUENCIES`). The first
station on one writes `fPipboyRadioMaxFrequency` 116 once
(`Radio._open_band`). The first 14 slots are unchanged, so no FNV station
moves, and FNV, with fewer stations, writes no setting. In game (new FO3
game, 2026-12-16) `getgs fPipboyRadioMaxFrequency` reads 116, so
Fallout3.esm's setting takes effect.

<a id="frequencies"></a>**One frequency per station across a game's plugins (2026-12-16, not yet played;
[#174](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/174)).** Each
plugin used to number the stations its records place (its masters' too) on
its own, so sibling DLC started on the same slot: Anchorage, The Pitt and
Zeta all wrote 112.5, Dead Money, Honest Hearts and Old World Blues 90.0.
All six stations are Everywhere in their ESM, so FO4 hears them in every
worldspace (Ignores Distance Checks) and the Pip-Boy picks one. A plugin with
several masters also numbered its masters' stations its own way: YUP,
Essential DLC Enhancements and The Frontier put Honest Hearts' station on
109.0 and Old World Blues' on 109.5, while the DLC wrote 90.0 for both. FO3
and FNV have no frequency; their Pip-Boy lists each station by name.

Now `radio.game_frequencies` allocates each plugin's stations once, from
its own records, after the plugins ahead of it (`radio._ahead`): the
game's own plugins (`GAME_PLUGINS`, release order) before it, all of them
for a mod, then its masters, each only when its TACT holds a station. A
station keeps its old slot (FormID order within its kind) when no plugin
ahead holds it, else takes the first free one (`radio.allocate`). Every
build looks a station up by its owner (plugin, object id), so all builds
agree. The base games are unchanged and no master needs a rebuild. The
lounge list gained 15.0 to 21.0 (13 slots).

Census of the exports (6 FO3 plugins, 16 FNV plugins and mods): 24 FO3 and
36 FNV stations, none closer than 0.5 to another of its game. Six move:
The Pitt's `DLC01RadioStation` 112.5 → 113.5, Zeta's
`DLC05AlienRadioBeacon` 112.5 → 114.0, Honest Hearts' `NVDLC02JedRadioTA`
90.0 → 109.0, Old World Blues' `NVDLC03Radio` 90.0 → 109.5, and NVBII's
lounge `aaClownSpeaker01` 13.0 → 14.5 and `aaBloodHammerSpeaker` 13.5 → 15.0
(Dead Money's lounges held those). Limits: two mods that are not each
other's masters still number their own stations alone, and an official
plugin exported later moves a mod's (or a later DLC's) station that took
its slot.

Story check: `zz_fo3_world/00_radio` and `zz_nv_world/00_radio`
tune to each DLC station of the test profiles (Anchorage 112.5, The Pitt
113.5, Zeta 114.0; Dead Money 90.0, Honest Hearts 109.0, Old World Blues
109.5, read back from the built plugins' XRDO), expect `IsPlayerListening`
1, then stop its program quest and expect 0: nothing else is on that
frequency ([how the pick works](../reference/fallout_radio.md#fo4-picker)).
On the 2026-12-16 runs every DLC station read 0. The cause was the cases, not
the stations: an earlier "gone" check (Galaxy News, the Vault 101 PA, Black
Mountain, the Ultra-Luxe lounge) lost the tuned station, which turns
Fallout 4's Pip-Boy radio off ([signal lost](../reference/fallout_radio.md#fo4-signal-lost)),
and every later check listened with it off. #189 turns the radio on again
(`Game.TurnPlayerRadioOn`) after every gone check; not yet confirmed by a
run. New-game probes hear the stations ([probes](#probes)).

<a id="radio-case-new-game"></a>**The radio cases start a new game (2026-12-16).** Aliases fill
and transmitters register only as a quest starts, and a program binds its
`Receivers` at first init, so on an older build's save those fixes may never
apply. Each radio case is first in its folder (`00_radio`): the run starts
it at the main menu and its `coc QASmoke` begins a new game on the current
build; the folder's other cases load their saves after it. A coc runs no
opening (Fallout 4's default player, no CG or VCG quest), so each case
stands in for the opening's end, the event the DLC start quests wait for:
Enclave Radio (`RadioEnclaveREF`, enabled by `CG04sunBlindSCRIPT` at the
vault door) and Radio New Vegas (`RNVTARef`, enabled by
`VCG01RemoveDocCarebear`). The DLC transmitters are then left to the DLC's
own scripts, as in the source game (`export/<DLC>.esm`):
- **Fallout 3.** The three programs (`DLC02RadioOutcast`,
  `DLC01Quest01Radio`, `DLC05AlienBroadcast`) are Start Game Enabled and
  run from the first frame; their transmitters start disabled and are
  enabled later by the start quests: The Pitt's after 30 s (`DLC01Quest01`
  stage 10), Anchorage's and Zeta's after 60 s (`DLC02OA1QuestScript`,
  `DLC05MZ1` stage 10). A transmitter enabled after its program started is
  what a player's game does, so the case restarts no program.
- **New Vegas.** Honest Hearts' and Old World Blues' start scripts start
  their programs (`StartQuest`, neither is Start Game Enabled) and enable
  the transmitter 5 s later; Dead Money's program is Start Game Enabled and
  its transmitter is enabled 30 s after Radio New Vegas.

Vanilla does the same: Nuka-World's and Automatron's transmitters also start
disabled, and no vanilla DLC radio quest is Start Game Enabled
([census](../reference/fallout_radio.md#fo4-census)).

<a id="probes"></a>**New-game probes (2026-12-16).** By hand, each in a new
game on the current build:
- **New Vegas.** Radio New Vegas 84.5, Old World Blues 109.5 and Honest
  Hearts 109.0 heard, and still heard after tuning to 8.5, a trip into the
  Ultra-Luxe casino and back.
- **Fallout 3.** `getgs fPipboyRadioMaxFrequency` reads 116; Anchorage
  112.5, The Pitt 113.5 and Zeta 114.0 heard.
- So a transmitter enabled after its program quest started is registered
  and heard with no help. A relist (PR #187: clear the alias and
  `ForceRefTo` again once the reference is enabled) did re-register, but was
  not needed and was reverted (#190).
- **Open:** Dead Money's transmitter was once still disabled 75 s into a new
  game, though its start script enables it 30 s after `RNVTARef` is
  enabled. Not looked into.

## <a id="programming"></a>Step 2: programming (researched 2026-10-21)

**FNV.** A station's lines are its quest's: the quest's one quest-level
condition is GetIsID on its talking activator (`RadioNewVegas` on
`RadioNewVegasTA` 0014DF02, `vCountryRadioQuest` on `vCountryRadio`
0016B46F). Lines are radio type (dialog type 7). A program is a topic
graph entered at the shared `RadioHello` and chained by Choices:
- Radio New Vegas, 216 lines: `RadioHello` (15) choosing `RNVNewsIntro`,
  `RNVNewsStory`/`Story2`/`Story3` (118), `RNVNewsTransition`,
  `RNVNewsPost`, `RNVMusicIntroGeneric`/`Specific`, `RNVMusic` (20 songs),
  `RNVDamStory`/`Outro`. Conditions: quest variables (242), globals (44),
  GetDead (16), objectives (11), quest completed, HasPerk, stages.
- Black Mountain, 186: `RadioHello` choosing 13 `RadioBMSegment` topics
  and `RadioBMMusic`; quest variables and GetDead.
- Mojave Music Radio (15), the lounges (6-8), Camp Guardian (8), NCR
  Emergency (33): `RadioHello` only, songs and short loops.
- A song line (`{Song 15 Blue Moon}`) plays its response sound (TRDT
  Sound, a SOUN naming `sound/songs/radionv/*.ogg`); its own recording is
  a 12 KB stub. Song lines keep play history in quest variables
  (`iLastSong1..3`) their conditions read.
- Flags: most lines Random (0x02); many Run Immediately (0x08).

**FO4 (Diamond City Radio, `RadioDiamondCity` 0001FA58).** The quest's
alias `Host` (forced to the station's `RadioTransmitter` reference, flag
0x4000, display name ALDN: the Pip-Boy's name for it) is the speaker.
Scenes play everything: Radio actions (type 6) on alias Host saying a
topic, or playing a sound (HTID, an SNDR): `DiamondCityRadioMusicScene`
(repeating) says a song-intro topic (45 lines; each line's fragment sets
`CurrentSong` and the play history `LastSong01..10`, which the lines'
conditions read), then one phase per song gated on `CurrentSong` plays
the song's sound (`sound/fx/mus/radio/diamondcity/*.xwm`). Travis's lines
name him as speaker (INFO ANAM, NPC 00002F26) for the voice type.

**Design (proposed 2026-10-21; built, then removed, below).** Per station: a quest with alias Host forced to the
transmitter (display name the station's); a speaker NPC copying the
holotape speaker with the station's voice type (as holotapes do); the
program as a repeating scene of Radio actions on Host, one phase per
topic of FNV's graph in the order the Choices give from `RadioHello`, each
phase saying its topic (FNV's conditions pick the line, the topic skipped
when none passes); a song line's recording is the song itself (the SOUN's
file, converted like the silent lines, no lip file). Open: FNV's Choices
on radio lines are not the player's; whether the engine follows the first
passing choice or picks one at random decides between that fixed order
and a script choosing the next topic.

**Built (2026-10-21; played in tests 3 and 4, then the per-topic scenes
were removed).** `Radio.program`, called as each
build quest is written:
- **Which quests.** Quest scope now also takes a quest whose own
  conditions name a placed base (a station quest's GetIsID on its
  transmitter; FNV adds a quest's conditions to every line): in the
  region the five stations' quests, `VFreeformBlackMountain` (Black
  Mountain's starts it) and `vGSRadioQuest` (step 3). 69 to 76 quests; no FormID moved.
- **Host.** Alias 2000 `Host`, forced to the station's transmitter
  reference; a line's GetIsID on its station maps to the transmitter's
  base (`Radio.form_map`). It has Uses Stored Text (0x4000) and a display
  name (ALDN), a message naming the station, as `RadioDiamondCity`'s Host
  (`RadioDisplayDiamondCity` 000FF981). The first play-test built neither:
  the Pip-Boy listed no station, and the programs' lines showed as plain
  subtitles. A station's alias needs Uses Stored Text before the Pip-Boy
  lists it ([Nexus thread](https://forums.nexusmods.com/topic/4786725-phase-limit-for-radio-quest)).
- **Disabled stations.** FNV places Radio New Vegas, NCR Emergency Radio
  and Black Mountain Radio initially disabled. Scripts enable them:
  `VCG01RemoveDocCarebear` enables Radio New Vegas when the player leaves
  Doc Mitchell's. The references keep the flag, so a save made past that
  point before this build has Radio New Vegas off until
  `RNVTARef.Enable()` runs again.
- **Speakers.** A line is said by a copy of the holotape speaker on the FNV
  voice type whose recordings folder holds it (`recorded_voices`), else
  the station's own (Black Mountain's has none: Tabitha's lines are under
  `CreatureUniqueTabitha`); 38 lines recorded nowhere are left out.
- **Topics and scene (removed).** The first design was one FO4 topic per
  FNV radio topic, ordered from RadioHello along the Choices. Each station
  had one repeating scene (`FNV_<quest>Program`) with a Radio action per
  topic, and each song line's recording was its song.
- **Why it was removed.** In play-tests 3 and 4 every station's lines
  ended in under 0.1 s (97% of 14,000 lines on a new save). The scenes
  cycled about 55 lines a second and buried the Papyrus VM: a lag spike as
  Doc hands back control, a 30 s door, no Pip-Boy, slow saves. Moving the
  frequencies into the Pip-Boy band did not stop it, and the cause is not
  found. Programs are now built only on vanilla's model
  ([playlist](#playlist)); a station with spoken lines is left out,
  counted.

<a id="playlist"></a>**Playlist: a songs-only station on vanilla's model
(built 2026-10-21, played 2026-10-21: Mojave Music Radio lists in the
Pip-Boy and plays, with no lag; replaced 2026-10-22 by the
[steps model](#steps-model)).** A station whose radio lines all play
a song (Mojave Music Radio's 15) is built like Diamond City Radio's music
scene (`DiamondCityRadioMusicScene`):
- **Pick topic.** FNV's lines become one topic, with their conditions (no
  song in `iLastSong1..3`) and result scripts. Each keeps its own short
  recording and carries `F3NV_RadioLine`, which sets the station quest's
  `F3NV_RadioPlaylist.CurrentSong` to its song as it begins (attached
  as Say Once's helper is).
- **Song phases.** After the pick phase, one phase per song, gated on
  `GetVMQuestVariable ::CurrentSong_var` equal to its number. Each plays
  the song's sound record through a Radio action's sound (HTID), as
  vanilla's songs do. Each sound record copies
  `MUSRadioDiamondBillieHolidayCrazyHeCallsMe` (category, Pip-Boy
  radio output model) and plays FNV's song file, converted to .xwm under
  `Sound\FX\FNV\songs\radionv` (`Sounds.song`). FNV names
  `songs\radionv\mus_*.mp3`, found as named, then as `.ogg`, then as
  `_mono.ogg` (`song_file`).
- <a id="stereo-songs"></a>**Stereo songs (2026-12-31, not built or
  played).** FNV's archive holds only the songs' `_mono.ogg` copies, which
  its world radios play; the stereo `.mp3` files the records name lie loose
  in `Data\Sound\songs` (48, and 4 more beside them). The export read only
  the archives, so every song came out mono. It now takes the game folder's
  loose `Music`, `Sound\songs` and `Sound\fx` as well
  (`bsa_extract.extract_loose_audio`), for the plugin without masters only.
  FO3's songs are in its archive.
- **Running.** The scene (flags 0x104, `RadioSilverShroudQuest_Music`'s
  without begin on quest start) is started by `F3NV_RadioPlaylist` as
  its quest starts. Every 5 s it is restarted if it stopped, as vanilla's
  `RadioFailsafeScript` does. A fault in a song therefore costs one pass
  per 5 s, not a spin.
- **Still wrong at first play.** The play-test log had a pick line every
  5.0 s, each ending in about 0.02 s. The scene stopped right after the
  pick, and the failsafe restarted it, so songs probably changed every
  5 s. Every radio dialogue line we built has ended this way.

<a id="radio-dialogue"></a>**Why radio dialogue played nothing (2026-10-21,
from Fallout4.exe; fix played 2026-10-22).**
- **The radio action.** `BGSSceneActionRadio` (vtable 0x24d3720) starts
  in slot 18 (0x416f80). A disabled or deleted speaker (record flags
  0x820) says the topic as ordinary dialogue. A registered transmitter
  (0xbdba50 finds it in the radio manager's table) says it through
  0x4f48a0, and a sound (HTID) plays through 0xbdb190.
- **When it ends.** The update (slot 21, 0x417510) keeps a topic action
  running while a count on the topic (+0x60) is at least 1; ours drops
  at once. So the line is chosen (its Begin fragment runs) but no audio
  starts.
- **The fix tried.** Vanilla's one radio speaker that is an unplaced NPC,
  like ours, is the subway announcer. `RadioSubway`'s alias sets Voice
  Types (VTCK, xEdit "Voice Types": NPC, FACT, FLST or VTYP) to the same
  NPC its lines name as speaker (`RadioSubwayAnnouncer` 000E6F76).
  `RadioDiamondCity`'s Host leaves it empty, but Travis is a placed
  actor. Each station's Host now sets VTCK to its speaker NPC, or a list
  when it has several (`Speakers.voices`).
- **Measuring it.** `F3NV_RadioPlaylist` traces each restart
  (`TES4Radio|<time>|restart|<scene>`). With the fix, Mojave's scene ran
  from 45 s to 200 s, a whole song, and Trudy's radio played complete
  songs (played 2026-10-22).
- **Unheard stations restart every 5 s** (measured in the four play-test
  logs of 2026-10-31 and 2026-11-01). A station nobody is tuned to says
  each line for about 17 ms. Its step ends at once (`short step`), and the
  playlist's timer starts it again. On 2026-11-01 each such station logged
  about 55 restarts in 12 minutes. Meanwhile, Mojave Music Radio, while
  listened to, held one line for 228 s. The loop is therefore the failsafe
  working as designed, not a fault, and silent intercoms are a separate
  issue ([talking activators](fo4_pipeline.md#talking-activators)). Every
  line said this way still ran its result script, until programs waited
  for a listener ([below](#heard)).

<a id="steps-model"></a>**Every station as steps (built 2026-10-22; Radio
New Vegas played 2026-10-22: news, sign-off, song intro and songs in
order).** `spike/radio_program.py`. It replaces the playlist and talk
stations with one model. That model also builds the stations mixing spoken
topics and songs, whose lines choose what follows (FNV INFO Choices):
- **Radio New Vegas.** RadioHello leads to an intro and a news story.
  Stories lead to another story, a transition or a sign-off; sign-offs to
  a song intro; intros to RNVMusic, songs that lead to another song.
- **Black Mountain.** RadioHello (15 songs) offers its 12 segments. Each
  segment line (no Random flag, FNV's order) leads to the segment again,
  and its last line back to RadioHello.
- **Steps.** A step is the set of topics a line chooses from; RadioHello
  is the first. A line without Choices, or naming a topic the station has
  no lines in, leads back to RadioHello. Steps are found breadth-first from
  RadioHello; topics not reached are left out, counted (NCR Emergency's
  RadioGoodbye).
- **Scenes.** One scene per step (flags 0x104, on the Host alias):
  - a Radio phase per topic of the step; after the first, each runs only
    while `Said` is 0, so the first topic with a passing line speaks;
  - a phase per song of those topics, gated on `CurrentSong`, playing the
    song's sound record, as before.
- **Lines.** Each line carries `F3NV_RadioLine` (Song, NextStep). As the
  line begins, it calls `F3NV_RadioPlaylist.LineBegan`: `Said` 1, its song
  (0 for spoken), its next step. FNV's Random flags and conditions still
  pick the line.
- **Moving on.** Each scene has an end fragment (`F3NV_RadioScene`,
  `Fragment_End`, SCEN VMAD per xEdit `wbVMADFragmentedSCEN`) calling
  `SceneEnded`. When a line was said, it clears `Said` and `CurrentSong`
  and starts the next step's scene. When none was, nothing starts: the
  playlist's 5 s timer starts RadioHello again once no step is playing. A
  step whose topics have no passing line can therefore never loop.
- **FormIDs.** RadioHello's topic and the first step's scene keep the
  keys the playlist and talk stations used (`DIAL radio <quest> pick`,
  `SCEN radio <quest>`). No existing record moves.
- **Voices.** A line is said by the speaker of the voice type its
  recording is filed under, else the station's (its VNAM, else the most
  common recorded voice among its lines). Black Mountain has no VNAM, and
  its 30 song lines have no recording; before this fallback all 30 were
  left out. A station with neither takes `MaleAdult01Default` (built
  2026-12-28, not played): Fallout 3's nine distress signals and the player
  homes' jukebox station have no VNAM and only lines that play a sound, so
  all 30 lines were left out and the stations were listed but silent. No
  New Vegas station is like that.
- **No silent loops.** FO4 ends a line with no audio at once, so a step
  whose only line has neither recording nor song would chain forever: the
  first spin's cause. Such lines are left out, counted, unless they lead
  on to another topic ([relay lines](#relay-lines)); FNV plays nothing
  for them either. The general store's `VGSStoreRadio` has one, naming
  `_nv_temp_billy_the_kid.mp3`, a file FNV does not ship, so it gets no
  program. As a safety net, `SceneEnded` does not chain a step back to
  RadioHello that ended within 1 s of its line starting (traced `short
  step`), nor more than five short steps in a row; the 5 s timer
  restarts the station.
- <a id="last-topic"></a>**What may follow what (#689, not yet built).** The
  games test a line's Link From against the topic just said
  ([rule](../reference/fallout_dialogue_start.md#link-from)): a Galaxy News
  song intro names the news it closes. A step is shared by every line that
  chooses the same topics (up to 37 of them on Galaxy News), so what was said
  is tested at run time. Each line tells the program its topic
  (`F3NV_RadioLine.SaidTopic`, kept as `F3NV_RadioPlaylist.LastTopic`: the
  FNV topic's object id, so a DLC's build agrees with its game's), and a line
  whose Link From is not ANY passes only as the program starts (0) or after a
  topic it names. A line that leads back to RadioHello tells 0, as the
  station then starts over. Lines that no longer play after some topic that
  leads to them: Galaxy News 381 of 781 (424 of 878 with Broken Steel), the
  Enclave's 85 of 167, Black Mountain 158 of 186, Radio New Vegas 9 of 216
  (nine generic song intros with a blank Link From, which its engine never
  reaches either).
- <a id="script-topics"></a>**Topics only scripts say (built 2026-11-08, not played).** 15 lines in the region are reached by no
  line's Choices; FNV's scripts say them at story moments: Black
  Mountain's music intros, Segment 12 and three event lines (GetHim,
  Static, DontTakeMyRaul), and NCR Emergency's RadioGoodbye. After the
  steps from RadioHello, each such topic starts steps of its own (in line
  order, then along its lines' Choices), so a converted
  `StartRadioConversation <topic>` finds it in `StepTopics`
  (`RadioBMDontTakeMyRaul`, Raul's hiring line). Existing steps keep their
  order and keys.

**Non-Pipboy stations (built 2026-10-22, not yet played).** FNV's 13
stations flagged Non-Pipboy are the casino and Tops lounges, Hanlon's
broadcast and ED-E's. Each becomes a transmitter where FNV places it, on a
frequency outside the Pip-Boy's band (`LOUNGE_FREQUENCIES`, 5.0 to 14.5,
1.0 or more from vanilla's out-of-band transmitters). The Pip-Boy never
lists them; a placed radio naming one (RNAM) is a receiver on its
frequency. None is in the Goodsprings to Primm region. Off the band the
Pip-Boy does not list them, and a lost or found signal does not switch the
radio for them ([off the band](../reference/fallout_radio.md#fo4-off-band));
the Ultra-Luxe's speakers hear it in its casino (2026-12-16 new-game run).

<a id="silent-script-lines"></a>**Silent lines with a result script (built
2026-11-19, not played).** A line with no recording and no song was left
out, since Fallout 4 ends a line without audio at once. Some of those exist
only for their script: FO3's RadioGoodbye "Message repeats." lines set the
stage that starts the quest when the player hears the station (MS16 stage 10
for Agatha's, MS18 stage 5 for the Rangers' signal). A silent line is now
kept when it has a converted result script; it ends at once after the
script runs.

<a id="relay-lines"></a>**Silent lines that only lead on (built 2026-12-28, not
played).** Galaxy News sends Three Dog's news of the player through a topic
of silent lines: each of `RadioGNRPlayerExploitsRELAY`'s 24 lines tests how
far one quest is and chooses that quest's news. Left out as silent, they cut
off every one of the 24 `RadioGNRPlayerExploits<quest>` topics, about 200
recorded lines. Four spoken karma titles without a recording and five
Dashwood lead-ins were left out too. A silent line is now also kept when a
Choice of its leads past RadioHello. As such a line ends at once,
`SceneEnded` follows a short step whose next step is past the first, five in
a row at most; then the timer restarts the station as before. New Vegas has
no such line.

<a id="heard"></a>**Messages only when heard (built 2026-10-21, not yet
played).** FNV plays a station's lines, and runs their result scripts,
only while the player listens. FO4's station scenes say every line
whether anyone is tuned in. The second play-test, on a new game in Doc
Mitchell's greeting, showed Camp Guardian's lines over and over as
top-left HUD notifications: each line's FNV script calls `ShowMessage`
(`TIF__0014ADA5` shows `NVCGHalfordRadio1`). Vanilla FO4 radio has no
subtitles. On FO4, each message a radio line (dialog type 7) shows is
guarded by `F3NV_Radio.Heard(akSpeakerRef)`
(`script_convert/radio_lines.py`). Its other statements run, as FO4's
stations do, so a playlist's song history keeps up. Heard checks that the
radio is on, the player is in range, and the player is tuned to the
transmitter's frequency, which comes from the `F3NV_RadioStation` script
on the transmitter base.

**Programs wait for a listener (built 2026-12-02, not yet played).** The
original FNV opening, recorded from New to VCG01 110
([the diff](fo4_source_recording_plan.md#diff)), begins no radio line in
five minutes; ours began 44 to 47 per station, every 5 s, each running
its result script. A program no script starts (not `OnDemand`) now
begins, and moves to its next step, only while `F3NV_RadioPlaylist.Heard`:

- the transmitter is enabled (`SetBroadcastState`), and
- `Game.IsPlayerListening(<frequency>)` (Pip-Boy on, tuned to it, in
  range), or one of the station's receivers is on, in the player's
  worldspace or interior cell, and within 2,500 units (the jukebox sound
  model's silent distance, `RECEIVER_OUTPUT`). The receivers are every
  placed radio naming the station (`Receivers`, now filled for every
  program; only an on-demand program switches them on), and SetNPCRadio's.

The 5 s timer checks it, so tuning in starts RadioHello within 5 s.
`F3NV_Radio.Heard`, the message guard, asks the program the same
question. A script-started program (`StartRadioConversation`) plays as
asked. Placed radios this touches, FalloutNV.esm: Mojave Music 49, Radio
New Vegas 39, Black Mountain 19, NCR Emergency 6; the lounges (heard only
through radios) Repcon 36, Gomorrah 21, Ultra-Luxe 19, Tops 17, Hanlon 7.

<a id="line-stations"></a>**A station its lines name (2026-11-07; built,
not played).** A program went only to a quest whose own condition names its
station (`GetIsID <TACT>`). Three FNV quests have no conditions and name the
station on each radio line instead: `VCampGolfHanlon` (Hanlon's suicide
broadcast, 8 lines), `vDialogueLily` (her grandkids' recording, 7) and
`VMSTopsPerformances` (4 lines over three Tops show radios). `station_of` now
falls back to the one station a quest's radio lines name, which covers the
first two; the Tops quest names three, and one quest holds one program, so
its 4 lines stay out.

<a id="stage-acts"></a>**The Tops stage acts (2026-11-07; built in a73fd8ec, not played).**
`VMSTopsPerformances` holds the radio lines of three talking activators:
the Lonesome Drifter (`TopsLonesomeDrifterRadio`, 3 songs and a closing
line), Bruce Isaac and the Rad Pack (a song and a closing line each). Its
script switches an act on (`SetBroadcastState 1`) and starts it
(`StartRadioConversation RadioHello`); the act's Goodbye line ("a null line
no one will ever see") ends it. Two changes reach them:
- **An act per quest.** F3NV_RadioPlaylist's state (`Said`, `CurrentSong`)
  is per quest, so one quest cannot run three programs. A quest whose radio
  lines name several stations and whose own conditions name none gives each
  station its own start-enabled quest (`Radio._acts`): its lines, Host
  alias, step scenes and playlist. Its forms are keyed by the quest's FormID
  plus the station's (`QUST radio <quest> <station>`, and the program's own
  keys with that suffix), so every existing program keeps its FormIDs.
- **A radio line by its topic.** The Drifter's three songs and Bruce's are
  typed Conversation on the line (INFO DialogType 1) under RadioHello, a
  Radio topic; programs took only lines typed Radio. They now take every line
  in a Radio topic (`radio_lines`). FNV has no other such lines; Fallout 3's
  `RadioEnclavePA` has 6.

<a id="start-radio-conversation"></a>**Programs a script starts (2026-11-07; built in a73fd8ec; its receivers
fixed after the 2026-11-14 play test, below).**
In FNV an act plays only when `TopsPerformerActivatorSCRIPT` calls
`StartRadioConversation RadioHello` as the performer walks on stage (its
`SetBroadcastState 1` calls are commented out), and its Goodbye line ends
it. The act is heard from its talking activator on stage; its "radio" is an
audio marker (`TopsDrifterRadioSpeaker` and the like, `marker_audio.nif`, no
script) that FNV never switches on. FNV scripts start eight stations this
way: the three acts, Hanlon's suicide broadcast, Lily's grandkids'
recording, Repcon, the NCR emergency radio, the FFEU07 beacon, and Black
Mountain at `RadioBMDontTakeMyRaul`. The converter used to leave every call a `TODO`.
- **The call.** On Fallout 4, `StartRadioConversation <topic>` becomes
  `TES4Polyfill.StartRadioConversation(station, "<topic>")` (RadioHello with
  no topic). The station's transmitter carries `F3NV_RadioStation`, which
  its program's playlist names itself on at quest start (`Playlist`, through
  the Host alias); the polyfill asks that playlist to start at the step whose
  first topic has that EditorID (`StepTopics`). It stops any step running
  first. A topic that starts no step is traced and does nothing.
- **On demand.** A program whose station a script starts (a live call, not
  a commented one), which the Pip-Boy does not list (Non-Pipboy), and which
  holds a Goodbye line does not start with its quest and is not restarted by
  the timer (`OnDemand`). FNV has five: the three acts and Hanlon's and
  Lily's recordings; Fallout 3 has none. Without the Non-Pipboy test, FO3's
  Galaxy News Radio (a script starts it once its relay is fixed, and it has
  a RadioGoodbye line) and the Vault 101 PA would have stopped looping. Its Goodbye lines end the run
  (`NextStep` 0) instead of returning to RadioHello. Starting it switches
  its receivers on (`Receivers`, `SetRadioOn`), since an FO4 transmitter is
  heard only through one: the acts' stage markers, Hanlon's Camp Golf
  loudspeaker. Every receiver of a placed station is written persistent
  (`Radio.keeps`), since `Receivers` is filled for every program: FNV does
  not flag most of them, and a temporary reference in the array binds as
  `<nullptr form>`, logged once per playlist at each load. The 2026-11-14
  play test showed it on the four on-demand playlists; keeping only those
  left 246 temporary receivers in 9 always-on playlists (Fallout3.esm 45,
  all Enclave Radio's; FalloutNV.esm 155, Dead Money 46), the errors of the
  2026-12 FO3 and FNV runs ([#176](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/176)).
- <a id="npc-radio"></a>**An NPC as the radio (built 2026-11-08, not played).** Lily's recording has
  no placed radio: after the player rests with her, `LilyMedicineTimerSCRIPT`
  starts it and `LilyREF.SetNPCRadio 1 VLilyGrandkidsRecordingREF` plays it
  through Lily (ED-E's effect does the same for his station). A station a
  live SetNPCRadio names gets one receiver activator on its frequency, an
  invisible `markers\MarkerDummy01.nif` as vanilla's
  `DN070_JamaicaPlainDummyRadio` (`Radio.npc_receiver`, the playlist's
  `NPCReceiver`). The call becomes `TES4Polyfill.SetNPCRadio(actor, on,
  station)`: the playlist places that receiver at the actor and switches it
  on (off deletes it). It stays where she stood, not following her.
- **Always on.** Every other program runs as before; a script's start
  restarts it at the step named, without touching receivers.

## <a id="receivers"></a>Step 3: placed radios (built 2026-10-21, played: Trudy's radio)

An FNV activator whose radio station field (ACTI RNAM, dropped by the
export, read from FalloutNV.esm: 24 activators) names a placed Pip-Boy
station becomes an FO4 receiver (`Radio.receiver`, `pack_acti`).
- **Record.** FNAM Is a Radio (0x10) and RADR: the station's frequency,
  volume 1.0, off until activated, static on weak signal, as
  `RadioDiamondCityReceiverOff`. The sound model is
  `SOMMonoWorldRadio_02500_Jukebox` (0023E390: full volume to 350 units,
  silent at 2,500). The default, `WorldRadioOutputModel_DO` =
  `SOMMonoWorldRadio_01600`, is full volume only to 150 units. On it,
  Trudy's radio was quiet unless the player stood right in front of it
  (played 2026-10-21). FNV sets no world-radio distance (its exe has none).
- **Scripts.** FNV's own carry over unchanged. Their `Activate` becomes
  `TES4_TwoStateActivator.DefaultActivate`, which ends in
  `Activate(akActionRef, true)`, the game's own activation, and that
  toggles a receiver. `GoodspringsRadioScript` marks the radio destroyed
  as it loads until the player knows about it; FO4's destroyed state, as
  FNV's, hides the activate prompt. Trudy's line 0010907C (her
  freeloaders) sets `bKnowAboutRadio`, and 00109083 ("something broke on
  the inside") runs `GSRadioRef.SetDestroyed 0` and gives `GSTrudyNote`.
  It then shows `GSBrokenRadioMsg` until the repair button sets `bFixed`,
  and activates.
  `VintageRadioStartOnSCRIPT` switches its radio on as it loads.
- **In the region.** 12 placed receivers:
  - Trudy's radio, 2 jukeboxes and 7 start-on radios, on
    Mojave Music Radio.
  - 2 on Radio New Vegas and 1 on Black Mountain, which have programs
    since every station runs as steps ([steps model](#steps-model)); only
    Radio New Vegas's program has been played.
  - Radios naming a Non-Pipboy station (the casino and Tops lounges) stay
    plain activators.

<a id="placed-on"></a>**Placed on (built 2026-11-24, not yet played).** A
FO3/FNV radio reference flagged Open by Default (`ONAM.OpenByDefault=1`)
is playing as the cell loads, and scripts read that as `GetOpenState == 1`:
Gob and Nova's radio talk in Moriarty's Saloon waits on
`MoriartysRadioREF.GetOpenState == 1`. Fallout 4 ignores a reference's
ONAM on a receiver: no vanilla receiver reference carries one, and on/off is
the base's RADR Starts Active, so vanilla keeps pairs (`HamRadio` 1 and
`HamRadioOFF` 0, `RadioInstituteReceiverPreWar` and
`RadioInstituteReceiverOff`). A receiver that some reference places on gets
a copy, its EditorID suffixed `On`, with Starts Active set
(`radio.switched_on`, FormID hashed from the source activator's), and those
references place it (`Radio.base_of`). Fallout3.esm: 16 of its 136
receiver references: Moriarty's and Bailey's GNR radios, an Enclave radio,
10 of the 19 Vault 101 loudspeakers, the Raven Rock PA, and the two
Underworld radios (whose scripts already count them on).

<a id="broadcast-state"></a>**Broadcast state (built 2026-11-04, not yet
played).** FNV's `GetBroadcastState` and `SetBroadcastState` read and
switch a station reference's broadcast. Dead Money's three radio scripts
(`NVDLC01RadioDogSCRIPT`, `NVDLC01RadioDeanQuestSCRIPT`,
`NVDLC01RadioChristineSCRIPT`) switch each companion's station off while
the companion is near. The converter emitted the read as a property and
dropped the write, so the scripts did not compile. On Fallout 4 both are
now `TES4Polyfill` calls (`commands_falloutnv.broadcast_state`): the state
is the reference's enabled state, since a disabled transmitter broadcasts
nothing. A station the build leaves out is None: it reads 0 and a set does
nothing.

## <a id="steps"></a>Steps

1. **Transmitters.** Each FNV station's placed TACT becomes an FO4
   transmitter at the same place, one frequency per station, its range
   from FNV's XRDO. Played: the stations show in the Pip-Boy's radio list
   where FNV's reach.
2. **Programming.** A station quest's radio lines play on its transmitter:
   the lines through the existing dialogue converter, each song's sound
   record read from FalloutNV.esm and converted as that line's recording
   (as voice files are), the selection the way vanilla's stations pick
   theirs, keeping FNV's conditions (news that follows the quests, no song
   twice in a row). Played: Radio New Vegas and Mojave Music Radio play in
   the Pip-Boy.
3. **Placed radios.** An FNV radio activator naming a station becomes an
   FO4 receiver on that station's frequency; its script carries over, so
   Trudy's radio in the Prospector Saloon plays once it is repaired.
   Played: ask Trudy about it, fix it, turn it on.

**Size:** M. Settled in steps 1 and 3: FO4's XRDO and RADR fields (xEdit),
and the frequencies (FNV has none; one per station, clear of FO4's own:
`FREQUENCIES`).
