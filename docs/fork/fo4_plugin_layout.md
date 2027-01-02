# The plugin layout, DLC, mod patches and incremental builds (2026-10-30)

Built: phases 1–4 (the game plugin as `FalloutNV.esm`, master-aware
FormIDs, layered export, Gun Runners' Arsenal and the courier packs),
phase 5a ([part E](#which-builds)), the story DLC's builds (phase 8, built
but not played: ROADMAP), the opt-in groundwork of phase 6 ([journal
units](#journal-units)) and [build parts](#build-parts). The game plugin
is played (the 2026-11-14 play test with every mod, ROADMAP `5dfaea5e`);
the DLC plugins are not. Not built: mod patches, record-level incremental
builds and the rules plugin ([phases](#phases)).

How the converted game is split into plugins so FNV's DLC and other mods'
content convert on top of it, and how a build remakes only the records a
change touches. Status lives in the ROADMAP; this file holds the design.

## Contents

- [Where things stand](#now)
- [The layout](#layout)
- [FormIDs across plugins](#formids)
- [Part A: a source with masters (DLC)](#dlc)
- [Part B: mod patch plugins](#mods)
- [Part C: the rules plugin](#rules)
- [Part D: incremental records](#incremental)
- [Part E: which plugins need a build](#which-builds)
- [Phases](#phases)
- [Save games](#saves)
- [Considered and left out](#left-out)
- [Open questions](#open)

## <a id="now"></a>Where things stand

Measured on the 2026-10-30 whole-map build, before this plan's phases.
Since then the game plugin is `FalloutNV.esm`, a DLC builds on a layered
source ([part A](#dlc)), and builds cache more work ([stage
times](#stage-times)); records are still not cached.

- **One plugin**, `FalloutNV.esp` (438 MB): 694,264 records, all but 19
  its own (the 19 are overrides of Fallout4.esm settings). Largest kinds:
  REFR 301,320, INFO 207,486, DIAL 66,236, CELL 30,109, LAND 29,180, SCEN
  14,835. Masters: Fallout4.esm, FalloutHelpers.esl, plus every
  plugin the replacement table names (`replacements.extra_masters`,
  `fo4_import/spike/cell.py` `MASTERS`).
- **FormIDs:** an FNV record made 1:1 keeps FNV's object id (`fnv_id`,
  which drops the master byte); a generated record's id is hashed from an
  authored key at a site (`derive_formid`) and kept in the ledger beside the
  plugin (`FalloutNV.formids.tsv`: 397,109 entries over 191 sites, 367,250
  of them `FNV made`).
- **One source plugin per build**, read without masters (`install.source_esm`
  and the export index see one plugin). A DLC can't be built.
- **Caching** covers work on assets and faces (`pipeline/work_cache.py`,
  keyed on inputs and `code_tag(module)`), not records. A whole-map rebuild
  is 29 to 34 minutes; the 2026-10-29 profile put 680 s in finishing,
  476 s in placed references' bases, 291 s in people, 288 s in the world,
  183 s in quests.

## <a id="layout"></a>The layout

| Plugin | Holds | Masters | Rebuilt when |
|---|---|---|---|
| `FalloutHelpers.esl` | Shared FO3/FNV helpers (actor values, helper quests, globals): as now | Fallout4.esm | Rarely |
| `FalloutNV - Rules.esl` | Our systems for FNV with no FNV record behind them: the combat rules perk, the player ability, game settings, type keywords, the skill gates perk | Fallout4.esm, FalloutHelpers.esl | A rules change: seconds |
| `FalloutNV.esm` | The converted game: every FalloutNV.esm record and what is generated from one | the above (XDI.esm no longer, since the [menu switch](fo4_dialogue_menu_plan.md#converter-built)) | A content change |
| `DeadMoney.esm` etc. | One per FNV DLC, its records and its overrides of FalloutNV.esm's | the above, the game plugin | That DLC changes |
| `FalloutNV - <mod> Patch.esp` | One per replacement source: overrides of our records pointing at that mod's | The game plugin (and DLC), the mod | The user's table changes |

FNV's own layout carries over: the DLC master on the game as FNV's DLC
master on FalloutNV.esm. The game plugin never names another mod. It is
`FalloutNV.esm`, flagged master, since 2026-10-30 (phase 1; it was
`FalloutNV.esp`): no save that matters existed, so the rename was made
while it cost nothing ([save games](#saves)).

The rules plugin is the one split with no FNV counterpart; it is worth it
only if it holds what changes most. It is [part C](#rules), last, and
optional: [incremental records](#incremental) may make it unneeded.

## <a id="formids"></a>FormIDs across plugins

The rules that already hold stay: 1:1 records keep FNV's object id;
generated records hash an authored key; the ledger keeps every id once
given. Added:

1. **Master-aware 1:1 ids.** An FNV FormID's master byte picks the FO4
   plugin: master 00 in a DLC is FalloutNV.esm, so the record is
   the game plugin's with the same object id; the DLC's own byte is the DLC
   plugin's own index. `fnv_id` takes the source plugin's master list and
   the build's FO4 master list and maps between them, never dropping the
   byte.
2. **Generated ids look in the masters' ledgers first.** Before hashing a
   new id at a site and key, a build asks each FO4 master's ledger
   (`<master>.formids.tsv`); if one holds the key, the record is that
   master's and is referenced, not made again. So a DLC gun's
   `FNV_WeaponSkillGuns` keyword is the game plugin's. A ledger ships with
   its plugin (it is already written beside it) so a user's DLC or patch
   build can read it. The key is put in that master's numbering first
   ([master ledger keys](#master-ledger-keys)), and a record every plugin has
   its own of does not ask ([own records](#plugin-own-records)).
3. **Overrides keep the master's id.** A DLC record overriding a
   FalloutNV.esm record is written as an override of the game plugin's
   record (the master's FormID, the merged data).

## <a id="dlc"></a>Part A: a source with masters (DLC)

FNV's DLC are dependents of FalloutNV.esm. Everything today reads one
plugin; the CLAUDE.md's "master-export blindness" is the failure to avoid.

1. **Layered export index (built 2026-10-30).** `export_records` reads an
   export's masters from its `_HEADER.txt` (`Master[i]`) and returns the
   plugin's own records, then each master's it does not override, by
   FormID; the owner is the FormID's master byte, so no record is tagged.
   An export whose master is not exported stops the build. Left on the
   plugin's own export for now: the dialogue unlock plan (`load_records`)
   and the spike-only readers in `dialogue.py` and `statics.py`; phase 4
   decides what a DLC build converts from the stack.
2. **Layered binary source (built 2026-10-30).** `install.source_walk()`
   walks the source plugin, then its master, each FormID once; the 47
   readers of `source_esm()` in 36 modules go through it (helpers that take
   plugin bytes through `plugin_walk`, None meaning the stack). FNV's DLC
   each have one master, `FalloutNV.esm`, with none of its own, so its
   FormIDs already read as the DLC's; a deeper stack raises until needed.
   Proved on Gun Runners' Arsenal (829 records): `python -m
   tools.validate.export_master_refs export/GunRunnersArsenal.esm` resolves
   1,756 references into FalloutNV.esm, 940 into the DLC and 28 engine
   forms, 0 unresolved; the binary and export stacks give the same counts
   (WEAP 301, LVLI 2,869, IMOD 91). A master byte past the plugin's
   masters is the plugin's own, as the engine reads it (one REFR does it).
3. **Layered master builds.** A DLC build needs what the game build made.
   Its ids come from FormIDs (a base-game record's FormID maps through its
   master byte) and the game's ledger (generated records, type keywords
   among them), both built in phase 2. What else it needs (forms by FNV
   name for script properties, converted scripts' names) is measured on
   the first DLC build; a manifest beside the game plugin only if FormIDs
   and the ledger don't already give it.
4. **Scripts.** Each plugin's scripts convert under their own prefix
   (`FALLOUTNV_`, `DEADMONEY_`...); a property naming a master's form fills
   through the master's FormID (step 3).
5. **Per-DLC content.** Each DLC's new creatures, mechanics and worldspace
   get the same treatment as the base game's, one plugin at a time, in the
   order [phases](#phases) gives; the content list is in
   [fo4_build_next.md](fo4_build_next.md) and the DLC answer of 2026-10-30
   (bomb collar, holograms, Sierra Madre chips, the Sink, implants, the
   Divide's ending, level cap +5 each).

**Proving it:** Gun Runners' Arsenal first (items, weapon mods, few
references), then the courier packs, then Honest Hearts. Each DLC build:
0 references into FalloutNV.esm unresolved, the game plugin's FormIDs
unchanged, FO4Edit clean with both loaded.

### <a id="dlc-build"></a>A DLC build (phase 4, built 2026-10-30)

```bash
py -3.14 -m fo4_import.pipeline.run --export export/GunRunnersArsenal.esm --out <dlc data>/GunRunnersArsenal.esm --data <dlc data> --scripts temp/fo4_scripts/GunRunnersArsenal.esm --plugin-dirs <game data> --mod-sources <app settings> --no-test-cell --replacements <table> NVDLC05VendorChestsCell
```

Before it: the DLC exported (records), its archives extracted into its
export (`asset_convert.sources.bsa_extract.extract_assets_for_file`), its
scripts converted (`script_convert.pipeline <export> --target fallout4`, same
`FALLOUTNV_` prefix: the namespace is the chain's game), and the game plugin
built. The cell argument is the DLC's own interior.

- **Its own data folder.** The DLC builds into its own folder (its own mod),
  the game plugin and its ledger found through `--plugin-dirs`; texture and
  sound staging, stale-file lists and archives stay per plugin that way
  (`<dlc> - Textures.ba2`, `<dlc> - Main.ba2`).
- **Masters.** The game plugin's masters, then it, then the DLC's own
  replacement mods (`source_ids.dependent_masters`), so a game record's
  FormID reads the same in both. A DLC built before its game plugin stops.
- **Content is what it holds.** Every base and item the DLC's plugin holds,
  own or override, is made (`cell.held_content`), and its own quests are in
  the build (`QuestScope.included(held=)`): GRA's setup quest is reached by
  no placed reference. A held override of a game actor (ACHR/ACRE) is held
  at the actor the game build made, its ledger id (`cell._master_form`),
  not at the source object id: game actors are not 1:1. Until 2026-12-09 it
  was held at the object id, so `master_overrides` judged every such
  override "changed by the build alone" and dropped it (Point Lookout's six
  Mirelurks, which it flags persistent and names, Broken Steel's 87, The
  Pitt's 4, Lonesome Road's 5), and the quest properties naming them
  stayed None ([D27](fo4_found_differences.md#d27)).
- **Assets and scripts layer** file by file, the DLC's first, as FNV stacks
  archives (`export_index.export_file`, `Layered`, `asset_root`): GRA ships
  its own `characters/_1stperson` clips but not the skeleton beside them.
  Scripts resolve the DLC's converted folder, then the game's; only the
  DLC's compile into its folder, the game's imported (`compile_into(masters=)`),
  so no second copy of a game script overrides it.
- **Game records.** A game record the built game plugin left out is the
  DLC's own copy, hashed from its FNV FormID (`COPY_SITE`): GRA's setup
  script adds its guns to 22 form lists the game build never reached. A game
  record the DLC build remade goes to `master_overrides.drop_unchanged`:
  identical, dropped; changed and held by the DLC, an override; changed and
  naming a DLC record (a base gun's ammo mods, a list of every gun), a form
  list merged (the game's entries, then the DLC's) and any other kind kept
  only when it loses none of the game's subrecords; anything else changed is
  the DLC build's context, dropped. The early skip of a master ledger's ids
  is off in a DLC build, since the game writes weapons under generated ids.
- **Start-game quests merge row by row** (`base.quest_merge`). The Ammo
  Type hotkey, condition and challenges quests hold one array per column; the
  DLC build remakes them from only what it reached. A rule per script keeps
  the game's rows and adds the DLC's new ones: rounds inside their ammo list
  (`ammo_switch.merge`), weapons, armor, round wear and wear perks, the
  repair rows on their side, armor tier groups renumbered onto the game's
  same eleven tiers (`condition.merge`), challenges with their stat groups
  renumbered (`challenges.merge`). Papyrus cannot grow these arrays at run
  time (128 entries; the game's are larger), so the merge is static.
  **Replaced:** the static merge broke when several DLC loaded (overrides do
  not stack); each plugin now holds its own rows in a source quest gathered
  at run time ([sources](fo4_condition.md#sources)), and `base.quest_merge`
  was deleted (`b72611d4`).
- **Its own subgraph race.** The engine adds every race carrying SADD on
  HumanRaceSubGraphData, as DLC06 does, so a DLC writes its own
  (`FNV_HumanRaceSubGraphDataAdditive_<plugin>`) holding only entries for its
  own guns' keywords (`guns.write_subgraphs`); the game's 6,767 stay its
  own.
- <a id="master-copies"></a>**What the game mod ships stays out of the DLC's
  folder** (`pipeline.master_copies`, 2026-10-31). A DLC build remakes the
  game meshes, materials, gun clips, animation data, textures and sounds its
  records reach. Once the build is done, a loose file byte-identical to the
  game data folder's file at the same path is deleted (`drop_loose`). A
  texture the game's last pack staged with the same signature (source path,
  size and time, or work-cache key) is not staged
  (`ba2_pack.share_masters`). A sound from the game's export that the game
  converted is not converted, and an old copy is deleted (`master_sound`).
  Files that differ stay, such as GRA's own `1hp` aim clips. Measured on the
  2026-10-31 GRA folder before the change: 10,549 loose files identical to
  the game build's (5,327 animation data, 3,666 actor clips, 890 meshes, 662
  materials), 1,610 of 1,631 shared textures with the game's signature, and
  115 sounds.
  **Archived masters (fixed 2026-11-30, not built).** Since the Main archive
  (2026-11-11) the game's files are no longer loose, so `drop_loose` found 28
  to 67 files per add-on and every add-on shipped the game's clips, animation
  data and materials again. It now reads the masters' Main archives for
  `Meshes` and `Materials` (not `Scripts`: the compile step reads them back),
  and the last master holding a path decides, as in game. On the built
  f3nv-0.23 archives (byte compare, nothing changed) it would leave out:

  | Add-ons | Files | MB | AnimationFileData |
  |---|---|---|---|
  | Nine New Vegas | 182,419 | 4,252 of 11,102 | 74,694 |
  | Five Fallout 3 | 40,819 | 895 of 3,748 | 15,097 |

  - **Which version plays changes** where one add-on ships a clip that differs
    from the game's and another shipped the game's copy: the copy won when it
    loaded later, now the add-on's own version always does, as its KF replaces
    the game's in FNV. Paths: Lonesome Road 1,119, Old World Blues 655, Gun
    Runners' Arsenal 444, Honest Hearts 66, Dead Money 26, no FO3 DLC.
  - The animation data skip (`anim_text_skip`) takes a file left to a master's
    archive as written while that archive is the same one.
  - Files add-ons share only with each other stay (the four courier packs share
    6,995 `AnimationFileData` files with each other, of which 5,348 are the
    game's).
- <a id="dlc-deleted"></a>**A record the DLC deletes.** FNV DLC delete game
  records with a bare Deleted (0x20) stub: Honest Hearts deletes 10
  references in `NorthernPassageINT` (its invisible cave door, a collision
  marker and 8 lamps). FO4 mishandles a plugin's deleted master reference,
  so the layered export reads such a placed reference as the game's, with
  Initially Disabled (0x800) set, which is xEdit's "undelete and disable"; the
  cell build then writes a disabled override. Any other deleted record is
  gone from the export view (`export_index._layered`).
- <a id="dlc-voice"></a>**Voice files by the plugin holding the line.** FNV
  files a line under `sound/voice/<plugin holding its INFO>/<voice type>/`,
  naming it by the INFO's FormID with the load-order byte 0: Honest Hearts'
  Joshua line `010101F6` is `honesthearts.esm/.../..._000101f6_1.ogg`, while a
  game line it changes stays in `falloutnv.esm`. `voice.fnv_folders` gives a
  voice type's folder in each plugin of the export in master-byte order, and
  `index_recordings` keys each file by its folder's byte. FO4 looks a line up
  under the plugin owning its INFO too, so a DLC build voices only its own
  INFOs (`voice.own_lines`); the master INFOs its builder carries are the game
  build's. Without that filter the first Honest Hearts build re-converted about
  180,000 of the game's lines under `Voice/HonestHearts.esm`.
  A plugin can record a master's line again by shipping a file in the
  master's folder, whether it holds the INFO or not: YUP has 23 for
  FalloutNV.esm (it holds 4 of those lines) and 19 for DeadMoney.esm, Goodies
  33, Broken Steel 1 (Three Dog). `spike/rerecorded.py` converts these for
  each of the master's INFOs saying the line, under `Voice/<master>/` in the
  plugin's own voices archive, which loads after the master's (#262).
- <a id="dlc-dialogue"></a>**Dialogue: only the DLC's lines.** A DLC build
  builds the lines its plugin holds (`say_topics.dlc_lines`): its own INFOs,
  and its overrides of game INFOs that change more than `PNAM` (the line
  before it, which FNV rewrites on a game line when a DLC inserts one beside
  it). Game quests the build reaches keep their scope and script names, but
  their lines, topics and scenes are the game build's. Honest Hearts holds
  1,238 INFOs: 1,236 its own (629 of them in 79 game topics such as Attack or
  PLAYERFIREWEAPON, all under its own quests) and 2 GREETING lines of
  `VDialogueMrHouse` that differ from the game's only in `PNAM`. Before this,
  the build rebuilt 6 game quests whole: 37,510 INFO and 18,199 DIAL
  overrides, plus 17,744 game lines minted again under DLC ids.
  `drop_unchanged` judges records inside a group as it does top-level ones
  (it used to keep a whole quest group as soon as one DLC record was in it).
  A game record whose children group keeps a DLC record stays, as the game
  plugin's own bytes when it changes nothing: the build's greeting and patrol
  quests and their topics hold the DLC's lines under the game's ids, the way
  an FO4 plugin adds a line to a master topic. The topic's TIFC count is
  left as the game's; xEdit compares it with `cpIgnore`. The masters' lines
  the build leaves out are still read for one judgment, whether a Choices
  menu's conversation can ever end (`Conversations._leaves`, through
  `Hub.outside`; `SayTopics.outside` keeps them from the one INFO pass):
  without them every menu answered by game lines looked never-ending, and
  YUP wrote `[Leave]` and a silent exit line on 682 menus (467 with no YUP
  line among their topics). With them, measured on the export without a
  build, none of the 682 keeps it; the game build has no outside lines and
  is unchanged. Left open: an ally's
  reply to a DLC bark ([bark replies](fo4_pipeline.md#bark-replies)) that
  only game quests answer is not copied, since the copy would hold the game's
  line under its game id. Honest Hearts has 6 such barks (3 Flee →
  FleeResponse, 3 AvoidThreat → AvoidThreatResponse).
- A master line the plugin edits changes the master's own INFOs instead
  ([a mod's edits](#mod-edits)).
- <a id="mod-topic-list"></a>**A plugin's listed topics always join its
  masters' topic list** (`Conversations.list_topics`, #607). The list is
  the step `menu hub`, and a step is built only when a line leads to it. A
  mod whose lines all end the talk, open Choices or edit a master's line
  never led back to it, so its own topics, and its new lines in the game's
  topics, were counted (`topics listed`) and never written. Of the 26 built
  plugins with listed topics, only Butch Overhaul lost topics of its own
  this way: 10, its whole hire conversation. The list's options and answers
  are keyed as before, so no record moves.
- <a id="dlc-master-scenes"></a>**A mod starts a game topic the game never
  starts itself** (#994). Each topic a script or a walk-up package starts
  needs a scene. The game's build makes one per topic its own scripts start,
  a mod's build one per topic its own quests have lines for, so a topic only
  the mod starts and only the game has lines for got neither. Such a scene is
  now built in the mod's greeting quest from the masters' lines
  (`quest_talks`, `Conversations._masters_lines`). Of every built plugin
  three scenes: Goodies' two packages for Arcade about ED-E and YUP's
  `VFSCalebMcCafferyEnd`. Not for GREETING or an engine topic, which every
  quest answers. `RaulPvtEdwards`, `ArcadeAboutAnderson`, `BMTabithaThanksYou`
  (FNV) and `LLKnickKnackConv1` (FO3) have no line in the source either.
- <a id="dlc-master-topics"></a>**A DLC script fills a game topic from the
  game build.** A DLC build names only the topics of its own lines, so a
  DLC script naming a game topic stayed empty: Broken Steel's `MQ11Script`
  says `MQ11PrimeActivationLine` ("Liberty Prime is online"), whose one line
  is Fallout3.esm's. A Topic property of the build's scripts that names a
  game topic now takes the game build's topic, found under the game build's
  own key (`DIAL <quest> <topic>`) in its ledger (`cell._master_topics`). A
  topic no game script says has no form there. When the plugin's own script
  says one, the build copies its game lines into a Custom topic of its own
  (`SayTopics.copy_topics`, #513): 4 topics in Goodies, 2 in Better
  Brotherhood, 1 in YUP, none in a DLC.
- <a id="dlc-station-quests"></a>**A DLC's override of a game station quest
  carries the whole radio program.** A later plugin's quest override wins in
  game, so it must hold everything the game build put on the quest: the
  `F3NV_RadioPlaylist` script and its properties, the Host and Transmitter
  aliases. Broken Steel overrides `RadioGalaxyNewsQuest` (Fallout3.esm
  `00022486`) and adds 98 GNR lines of its own. Its build read only its own
  lines (`dlc-dialogue`), none of them RadioHello, so the program had no step
  (`radio line left out (topic not reached from RadioHello)`: 104) and the
  override kept 2 of the game build's 5 aliases and no playlist; in game GNR
  was never heard (`no playlist` traced on every load, issue #43).
  - A station program reads its quest's lines with the masters'
    (`SayTopics.with_masters`), each where the oldest plugin holding it lists
    it (`export_index.oldest_first`); station references and receivers are
    ordered the same way.
  - The station's transmitter is the game build's, so the build's condition
    map names it when a built master holds it (`Radio.form_map`, through
    `in_masters`). Every GNR line ANDs in its quest's condition, GetIsID of
    the station: with only this build's transmitters mapped, all 874 Broken
    Steel GNR lines read "never true in this build", none converted and the
    program was dropped whole (`radio songs` counted, no `radio programs`).
  - The game's lines a DLC changes but does not hold are dropped as changed
    by the build alone (`drop_unchanged`), so the game build's copies, with
    its NextStep and Song values, play. The DLC build must number steps and
    songs exactly as the game build did: `radio_program.views` replays each
    master build's own view of the lines (`export_index.master_views`, its
    songs from the source stack past the newer plugins), keeps those steps
    in their places and numbers its songs first; the DLC's new steps and
    songs follow. From the plugin's view alone, Broken Steel deletes a game
    line and adds a song to another: 48 of the 73 GNR steps moved and only
    60 of 204 game songs kept their number; replayed, all of both do
    (scratch check on the exports, speakers stubbed).
  - Every generated record takes the game build's id under the same key
    (`LedgerWriter.derive_formid`); those unchanged are dropped
    (`drop_unchanged`), the game's lines are voiced by the game build
    (`dlc-voice`).
  - The steps then lie in two plugins, so the playlist names each step's
    plugin (`StepFiles`) when they differ, else one `StepFile`.
  - The quests also see the masters' built references (`cell._master_refs`):
    a station's transmitters and receivers, and an objective's target.
    Broken Steel's `MQ11` override had lost 2 target aliases this way.
  - Census (2026-12-16, exports): the only overrides of a game or DLC station
    quest are Broken Steel's GNR and YUP's `NVDLC01RadioElijah` (27 changed
    lines) and `NVDLC03RadioBroadcast` (10), neither adding steps. YUP
    numbers Old World Blues 03 where Old World Blues' own export has 01; its
    `NVDLC03RadioBroadcast` program still takes the DLC's ids
    ([master ledger keys](#master-ledger-keys)). Outside station programs, only YUP
    holds lines testing a master's station (9, in `vDialogueLily` and
    `VCampGolfHanlon`); they now convert as the game build's do.
- <a id="dlc-quest-speakers"></a>**A DLC's override of a game quest with
  conversation lines keeps its Speaker and Listener.** The game build gives a
  quest with lines the empty Speaker alias (0) and Listener (1000), and
  numbers its objective targets from 1. A DLC build reads only its own lines
  (`dlc-dialogue`), so an override of a quest whose lines are all the game's
  had none: it lost both aliases and its targets moved down one, so alias 0
  became a target and the game build's conversation scenes, which still play
  on the quest the override replaces, named a Speaker it no longer had
  (issue #180). `SayTopics.spoken` also asks each master build's view
  (`export_index.master_views`) for a master's quest.
  - Census (built plugins and exports): Broken Steel `MS11` (lost 0, 1000;
    9 targets moved), Old World Blues `Generic` and `GenericFeralGhoul`;
    from the exports only, YUP `GenericFeralGhoul`, `VMS11` and
    `VHDHouseBattle`, of 113 quest overrides (Broken Steel 4, Old World
    Blues 2, the FNV packs 5, YUP 92, four other mods 10). No override has
    lines its masters' quest lacks.
- <a id="dlc-greeting"></a>**A dependent plugin opens the greeting with its
  own line** (2026-11-10, not yet played). Every talk starts from one silent
  Greeting line ([greeting scene](fo4_pipeline.md#greeting-scene)), which
  passes only for the speakers the GREETING lines name. A mod build keyed
  that line `INFO greeting GREETINGS`, so it took the game's id; its copy
  named only the mod's speakers, lost the game's conditions, and
  `drop_unchanged` dropped it. The game's line names only the game's
  speakers, so a mod's own NPC passed no Greeting line and activating her
  did nothing (NVWillow's Willow: FalloutNV.esm's line has 814 conditions,
  none hers; NVWillow.esp held no opener at all). Her GREETING lines did
  reach the game's greeting scene, under its topic. When the shared
  `FNV_Greetings` quest is a master's (`cell._opener_home`), the opener now
  sits in a start-game quest of the plugin's own, `FNV_Greetings_<plugin>`,
  keyed `GREETINGS <plugin>`, and still starts the game's greeting scene. It
  is a quest of its own because no Fallout4.esm quest holds two Greeting
  topics (325 topics, 325 quests). It names only the speakers the game's
  built opener does not (`conversation.opener_forms`; FalloutNV.esm's names
  584), so a game NPC a mod adds greetings to (YUP) still opens through the
  game's line and its force-greet lists; with none left, no opener is
  written, though the mod's lines still join the scene. Left open: a mod's
  force greet on a game NPC still opens nothing. The game build's keys are
  unchanged.
- <a id="dlc-prompts"></a>**A reworded option in a game menu keeps the
  game's place.** (XDI-era: pads, `_slot` and `prompt_places` went with our
  own menu model on 2026-11-11, `9c8f374a`,
  [menu as built](fo4_dialogue_menu_plan.md#converter-built).) A menu's options and answers pair by position: the
  player's topic holds each option and its pads, the speaker's topic its
  answers in the same order, and the engine tries the answers from the
  picked option's place on. An option's FormID was keyed by its prompt text,
  so a plugin rewording a game line's prompt (YUP fixed spacing and case in
  21 Topic-list options, and reworded a few) wrote a new option, while its
  answer kept the game's id and place. YUP's plugin added 54 options and 31
  answers to the Topic list's two topics; every game option after them
  answered 23 places too far down, missed its line and fell through to the
  silent `[Leave]` exit. Vulpes Inculta's "I'll do as you ask." ended the
  scene without his farewell, whose result script ends his force greet, so he
  greeted again (Papyrus trace, 2026-11-10). Keying the option by the
  master's prompt (first fix) cut YUP's unbalanced game menus from 124 to 6,
  but Vulpes's hub still had 34 options to 31 answers: YUP gives two of
  Jimmy's three "I hear you were a slave of Caesar's Legion." lines
  (0015697A, a prompt and two pads in the game) a new prompt, "Tell me about
  yourself.", splitting one option into two, and the second took new ids
  while its answers sat in the game's pad slots. `Conversations._slot` now
  keys each option and pad by the game slot of the answer beside it: the
  master prompt's option or `pad N`, N its line's place among that topic,
  quest and prompt's master lines (`say_topics.prompt_places`, record
  order), falling back to the plugin's own text when the slot is taken. A
  build without masters is unchanged; on the exports the official DLCs move
  0 lines. The YUP build of 2026-11-10 19:36 has the shared Topic list
  balanced and 5 menus left (8 extra options), two causes:
  - **Shared Infos:** a topic borrowing another's lines (00167494, Francine
    Garret's `[Speech 35]` pair, a copy per quest) keys its copies by text,
    since `_slot` skips borrowed copies; YUP's single spaces miss the game's
    double-spaced prompts. `prompt_places` would need the copies, in
    SharedInfo order after the topic's own lines.
  - **The mod's ledger shadows the master's:** `derive_formid` takes the
    plugin's own kept id for a key before a master's, so a key YUP kept from
    an older build ("It's time for us to part ways. ... pad 4") stays a new
    record though the game has it. Every mod ledger holds such keys (YUP 572,
    52 INFO and 35 DLBR among them; most are `FNV gun anims KYWD`, in DLCs
    too). Taking the master's first is drift in every plugin: not done.
- <a id="dlc-placed"></a>**Game refs in the DLC's worldspace and cell groups.**
  The cell builder adds worldspaces and cells as pre-built groups
  (`add_raw_group`), which `top_records` and `patch_records` skip, so
  `drop_unchanged` never judged a placed ref, navmesh or LAND. Honest Hearts
  shipped 33,357 REFR, 969 ACHR, 69 NAVM and 2 PHZD overrides identical to
  FalloutNV.esm's, and Dead Money 30,352 REFR and 938 ACHR (found by
  `preflight --audit dlc`), though their sources override 94 REFR and 3 ACHR,
  and 165 REFR. `FO4PluginWriter.raw_groups` and `patch_groups` let it prune
  those groups like nested records: a game cell or worldspace heading a kept
  ref stays as the game's own copy. A masterless build never calls it.
- <a id="world-bounds"></a>**An overridden world keeps its size (#492, not
  built).** The last plugin's world record wins, bounds (`NAM0`/`NAM9`)
  included. Ours held the area of the cells that plugin touches, so Zeta gave
  the Capital Wasteland one cell and Honest Hearts the Mojave one. Automatron,
  Far Harbor, Nuka-World and Vault-Tec all repeat the Commonwealth's whole
  -96..96. The bounds now cover every cell the world has in the layered
  source. What play showed of the small ones is not known.
- <a id="dlc-stale-ids"></a>**A master ledger id the master no longer holds.**
  A game ledger keeps every id an earlier game build derived, including ones
  for records it no longer writes: `FNV AMMO 1469274`
  (`AmmoSmallEnergyCellTurret`) keeps `EC9262`, but FalloutNV.esm no longer
  holds that ammo. Dead Money took that id, then `drop_unchanged` dropped its
  record as "not in its master", leaving 3 references dangling.
  `LedgerWriter.use_master_ledgers` now takes the built masters' FormIDs
  (`CellBuilder.in_masters`), and a master id only counts while its master
  holds it. Otherwise the key hashes to the DLC's own copy, as `fnv_id` does.
  No shipped id moves: the master never held the record, and a masterless
  build passes no FormID set.
- **A master's ledger numbers records its own way**
  ([master ledger keys](#master-ledger-keys)).
- <a id="dlc-shadowed-ids"></a>**A master's id wins over the plugin's own kept
  one** (2026-11-11, the save-break build). `LedgerWriter.derive_formid` took
  the plugin's own ledger entry for a key before a master's, so a key a
  plugin kept from a build made before its master held the record stayed the
  plugin's own copy for good. It now asks the masters first (`from_master`,
  still only while the built master holds the id) and drops the plugin's own
  entry for that key. Measured on the deployed ledgers and plugins of
  2026-11-10, keys that move to the master's record: HonestHearts 28 (26
  `FNV casino`), DeadMoney 7, GunRunnersArsenal 4, TribalPack 3, LonesomeRoad
  2, OldWorldBlues 2, CaravanPack 2, ClassicPack 2, MercenaryPack 2; 0 in
  YUP, NVWillow and every other mod build. FalloutNV.esm has no masters and
  is unchanged. The earlier estimate (YUP 572) counted keys in both ledgers
  without the held test: YUP shares 1,847 keys with the game ledger, and the
  built game holds none of them (1,756 of the game ledger's 1,842
  `FNV gun anims KYWD` ids are stale).
- <a id="dlc-poses"></a>**A dead actor on a game base.** A DLC's placed corpse
  can use a game NPC or creature (a dead wastelander, a molerat). Its ragdoll
  pose needs the base's race skeleton, so `ragdoll_pose.Poses` also reads the
  built masters' NPC_, LVLN and RACE records (`_master`), and looks for a race's
  loose skeleton in their data folders too (a game own-rig race such as the
  nightstalker). Before this, Dead Money left out 41 poses as "no FO4 ragdoll":
  33 human, 3 molerat, 3 nightstalker, 1 Mister Gutsy, 1 sentry bot.
- <a id="dlc-lod"></a>**LOD is not in a plugin build.** The
  [LOD bake](fo4_terrain_lod_plan.md#p5) makes it once for the whole load
  order, so what a DLC or mod places in a game worldspace is in that world's
  distant land and objects. When each build baked its own, a DLC placing refs
  in a game worldspace (Honest Hearts' Northern Passage corner of WastelandNV)
  covered only its region, and the same tile names replaced the game's
  whole-world tiles: its 3 WastelandNV object tiles were 3–8 times smaller.
  The texture staging prunes worldspace LOD textures a build no longer writes
  (`ba2_pack.OWN` includes `terrain/fnv_`); before, Honest Hearts' 3 old
  WastelandNV object-LOD textures stayed staged and packed into its
  `Textures.ba2` (`preflight --audit dlc`, master-files).
- <a id="dlc-lists"></a>**A game form list the DLC adds to.** Two plugins
  overriding one record do not stack: the last loaded wins, and the other's
  entries are gone. A play test found every DLC's weapons and armor without
  condition, because Honest Hearts (last in the load order) overrode the
  game's condition quest with only the game's and its own items
  ([the fix](fo4_condition.md#sources)). So a DLC build overrides no game form
  list it only adds to. `master_overrides.added_forms` finds the new entries
  (every other subrecord alike; kind "list entries added at run time", also
  for a list the DLC holds in its source), and `spike.list_adds` writes one
  start-game quest per DLC (`FNV_FormListAdds_<plugin>`) whose
  `F3NV_FormListAdds` script puts each one in its list (`FormList.AddForm`,
  kept by the save, stacking across plugins). An added entry naming a record
  of the DLC that the build never wrote is left out. Two lists paired by
  position (the standings' crime-tracking factions and their crime counts)
  must take every plugin's additions in the same order, and every plugin
  adds as a new game starts, so they take turns (`F3NV_State.AddForms`). A
  list's added entries are not
  its authored ones (`BGSListForm::tempForms`, not `forms`), so native code
  must read both; the F3NV DLL's Pip-Boy tabs do (`pages.cpp` `ListIds`).
- <a id="dlc-perks"></a>**A game perk the DLC adds entries to.** Perk entries
  cannot be added at run time. Honest Hearts, Dead Money and Gun Runners'
  Arsenal each overrode `FNV_Ninja` and `FNV_CombatRules` with their own
  weapons' entries added (40 to 80 subrecords), and the last loaded won
  (`preflight --audit dlc`, shared PERK). Now a perk whose DLC copy keeps its
  head and every game entry and only adds entries
  (`master_overrides.added_perk_entries`, whole PRKE…PRKF blocks) is not
  overridden. `list_adds` writes a hidden perk of the plugin's own
  (`<EditorID>_<plugin>`) with those entries. Each entry gets `HasPerk <game
  perk>` first in its perk-owner tab (tab 0), so it applies exactly when the
  game perk would; FO4 evaluates OR before AND, so an AND-ed first condition
  gates the whole chain. The list-adds quest gives the player that perk at
  start.
- <a id="dlc-script-bases"></a>**An actor base a script names.** A script's
  `ActorBase` property (`GetDeadCount` on a spawn's base) was filled only
  from the bases the build had made when the property was filled. Honest
  Hearts' `NVDLC02MS02QuestSCRIPT` names five bighorner bases its build makes
  later, so all five were None. The quest is Start Game Enabled, as in FNV,
  and its five-second timer ran in Goodsprings, failing about 1,500 times in
  23 minutes of the user's log. `attach.ObjectScripts.actor_base` makes the
  named NPC or creature base on demand.
  - **First version.** It made the base through `builder.base`, as for a
    placed object. That never worked: `CellBuilder.base` makes only the
    `PLACED` types, and no NPC_ or CREA is among them. Its test stubbed
    `builder.base`. The user's 2026-11-04 log still showed `MS02` failing,
    plus Lonesome Road's Start Game Enabled `NVDLC04DivideSupport`. Its
    authored 0.1 s delay calls `GetDeadCount` on two templated tunneler
    creatures (`NVDLC04DivideCaveTBrute`, `...TVenom`) every pass: 4,266
    errors in 12 minutes. The script engine ran 0.5 to 1.9 s behind (a 3 s
    `Wait` came back after 3.5 and 4.9 s), and each talk paused about as
    long before the greeting's `OnBegin` started its scene.
  - **Now.** It makes the base through `Npcs.actor_form`, as a template
    does: an NPC's base, a creature's (a templated creature's template
    actor) or a leveled list's. A base that is already made keeps its
    FormID.
  - **Before the people stage (2026-12-13, not built or played).** An
    activator, door or container is written while the references get their
    ids, before the build makes its Npcs, so an `ActorBase` its script names
    stayed None and whatever it spawns never came. In the installed plugins
    that was 35 properties on 25 bases (FO3 5, FNV 17, Anchorage 1, Broken
    Steel 3, Point Lookout 2, Zeta 7): the radroaches on the vault guards
    (`CG04RadroachSpawn`, 53 "Cannot place a None object" in one test run),
    the Enclave waves and Taft ghouls of "The Waters of Life", the Nellis
    ants, the Legate's camp, Freeside's thugs. `actor_base` now reserves the
    FormID the actor will be made on (`npcs.reserved_actor`) and
    `make_pending` makes it once the people stage has run, as packages
    already did. The build log counts `ActorBase property reserved, made`
    and `... not made`; one not made is cleared with the dangling ones.
  - **A name starting with a digit (same date).** Papyrus spells 1ECookCook
    `d1ECookCook`, and the lookups never took the `d` off again, so about 25
    properties stayed None: the three fiends "Three-Card Bounty" counts
    dead, the 40mm and 25mm grenade explosions, cells, `188MapMarker`.
    `constants.source_names` gives the spellings to try, the name as it is
    first (`d1PurifiedWater0r30h` is authored with its d).
  - `NVDLC02MS01`'s `GhostOfSheREF` and duplicates stay None while HH's yao
    guai creatures (`nvdlc02\creatures\yaoguai`) have no FO4 base: that is
    creature coverage.
- <a id="dlc-say-once"></a>**Say Once markers.** Quest stages cannot be added
  at run time, so a DLC whose master holds the Say Once marker quest
  (`FNV_TES4SayOnce`) gets its own (`say_once.SayOnce`: key
  `FNV_TES4SayOnce plugin`, EditorID `FNV_TES4SayOnce_<id>`), holding its
  lines' stages. Before this, each DLC overrode the game's quest with its
  stages merged in, and only the last-loaded DLC's lines kept their markers.
  (Before the merge, Honest Hearts' copy was dropped and FO4Edit found 866
  Say Once conditions naming a stage that never shipped.) A line a master
  already stages keeps that master's marker, and only when the built master
  plugin has the stage: a ledger never forgets, so it still lists lines its
  plugin stopped staging (39 of FalloutNV's 3,498, all of Gun Runners'
  Arsenal's, whose marker quest is gone). Trusting it left 23 of YUP's 1,211
  markers and 2 of Goodies' 380 naming a stage or quest that is not there,
  so those lines could repeat (#410, measured 2026-12-26; the other 13
  built plugins had none).
- **The game plugin's files stay the game's.** Only the game build writes
  the level-up options' MCM page (a second would set a DLC's copy of the
  rules quest) and copies `F3NV.dll`. (It also wrote LevelUpMenuEx's ini,
  until that was [dropped](fo4_level_up_plan.md#dropped).)
- **Two DLCs overriding one record** (a form list, a merged quest): the one
  loading last wins, each holding the game's entries and its own. Met in play
  with seven DLCs and packs loaded: condition, the Ammo Type hotkey and
  challenges kept only Honest Hearts' items. Those systems now gather every
  plugin's rows at run time ([condition](fo4_condition.md#sources),
  [form lists](#dlc-lists), [Say Once](#dlc-say-once), the level-up menu's
  [perk and trait tables](fo4_level_up_plan.md#tables)), and no DLC
  overrides their quests or lists.

**Gun Runners' Arsenal, measured:** 979 records (38 guns, 160 weapon mods, 27
ammo, 131 leveled lists, 51 recipes, the vendor chest cell with 23
references, the setup quest and its 21 scripts, all compiling); FO4Edit 0
errors with FalloutNV.esm loaded (`tools.validate.fo4_check`; on 2026-10-30 FO4Edit twice stopped at its Module Selection window despite `-autoload` and wrote no result until OK was pressed). Overrides of the game: the 5 vendor loot
sacks (its 3 new items each), 32 form lists merged, Ninja and the combat
rules perk (supersets), and the three quests merged (2026-10-31): the Ammo
Type hotkey 20 → 21 lists and 68 → 96 rounds, condition 197 → 235 weapons and
20 → 27 round wear marks, challenges 61 → 78 (GRA's 17). Its own subgraph
race: 2,285 entries, all on GRA's 35 gun keywords. Its folder also held
4,190 loose files identical to the game mod's, remade on the way (left out
since 2026-10-31, [master copies](#master-copies); not rebuilt yet), and 179 first-person
pistol poses that differ on purpose: GRA ships its own `1hp` aim clips,
which FNV loads over the game's. Left out: the 94
references in `TestMentats`, a debug cell the game never built. GRA has no
voice files; voice is now filed by the plugin holding the line
([voice](#dlc-voice)).
Not played.

### <a id="courier-packs"></a>The courier packs (built 2026-10-31)

Caravan, Classic, Mercenary and Tribal: 5 to 19 records each, built as
four plugins in their own folders (`temp/profile_data_<pack>`):

```bash
py -3.14 -m fo3fnv_export -f CaravanPack.esm --data-dir <FNV>/Data
py -3.14 -m script_convert.pipeline export/CaravanPack.esm -o temp/fo4_scripts/CaravanPack.esm --target fallout4
py -3.14 -m fo4_import.pipeline.run --export export/CaravanPack.esm --out <pack data>/CaravanPack.esm --data <pack data> --scripts temp/fo4_scripts/CaravanPack.esm --plugin-dirs <game data> --mod-sources <app settings> --no-test-cell --replacements <table>
```

(`extract_assets_for_file` takes the export ROOT; it also copies FNV's
loose music, 522 MB, which a pack does not need.)

- **No cell.** A pack places nothing; `run.py`'s cell argument is optional
  and `cell.build(None)` builds only what the plugin holds: `interiors.reached`
  starts from no cell, `_rooms` places every interior as an ordinary one, and
  no CELL group is written when it would hold none.
- **Records in FalloutNV.esm's range.** Each pack's records carry master byte
  00 (the export calls them overrides) but FalloutNV.esm holds only one of
  them, `VDLCPackQuest` (the given-items flags). They build as the pack's own
  copies (`COPY_SITE`), as GRA's did. `VDLCPackQuest` too: the game build
  never reached it, so each pack carries its own copy, its flags its own.
- **Adopted scripts.** A game script a pack uses that no built master's
  Scripts folder holds (`FALLOUTNV_VDLCPackQuestSCRIPT`: its quest only a
  pack reaches) compiles into the pack's (`script.adopted_scripts`); before,
  the pack's quest named a script that existed nowhere and its `GameMode`
  check would never give the items.
  <a id="adopted-types"></a>The scripts an adopted script names as types are
  adopted too (`script.with_types` walks the masters' folders from every
  attached script, not the build's own alone). YUP and Better Brotherhood
  hold FNV's unplaced bobbleheads (through `TestQAMisc`), so they shipped
  the 20 `FALLOUTNV_Bobblehead*Script` but not `FALLOUTNV_BH01QuestScript`,
  the quest whose variables they count: FalloutNV.esm's build reaches no
  bobblehead, so no master holds it compiled.
- **Meshes FNV never shipped.** Classic Pack's 10mm pistol names seven
  mod-variant statics whose meshes are in no archive; a base whose model no
  export layer holds is left out, counted (`CellBuilder.record`), not a crash.
  A light or activator is made without the model instead, so it still works:
  Honest Hearts' hot plate (`NVDLC02CraftingOven01`) wears Dead Money's mesh,
  which only `DeadMoney - Main.bsa` ships.
- **Effects on the master's MGEF.** The export left every DLC effect naming a
  FalloutNV.esm effect blank (`EFID=`); fixed in the exporter
  ([master effects](../commentary/fo3fnv_export_records.md#master-effects)),
  which also fills GRA's 34.
- **Plain spells.** A script's Spell property naming a spell that is no
  ability and not all script effects (the Vault 13 canteen's heal, cast every
  5 minutes while carried) converts as a fire-and-forget spell on self, its
  effects a consumable's (`ScriptEffects._plain_spell`); it was left out.
  The base game's scripts gain these too.

### <a id="multi-master"></a>A source with several masters

Every FNV DLC lists only FalloutNV.esm, but most mods list FalloutNV.esm and
the DLCs (all of Viva New Vegas: YUP, Better Brotherhood, Placement Fixes).
A FormID's top byte indexes its own plugin's master list, so a master read
behind the source names forms by its list, not the source's: Honest Hearts'
own `01xxxxxx` is `02xxxxxx` in a mod listing Dead Money first. One
master works only because FalloutNV.esm is `00` in both. SourceIds (FNV
to FO4) already handles any master count; what reads the masters' data
behind the source renumbers it.

- **The map.** `master_space.byte_map`: a master's index i is the
  source's index of that master's i-th master, its own index the source's
  index of it. A source need not list its masters' masters
  ([below](#unlisted-masters)). A master on masters of its own (a mod
  on YUP) composes: each export is renumbered into its child's numbering as
  it is layered. FalloutNV.esm and every DLC have one master, so their map
  is the identity and is never applied: nothing an existing build makes
  changes.
- **Exports** (`export_index.master_records`). Keys classified by
  `data/export_formid_keys.json`, from a census
  (`tools/generators/gen_export_formid_keys.py`) over the FNV, DLC,
  courier pack, FO3 and Anchorage exports: 151 keys only ever hold record
  FormIDs, 5 never do, and 6 were mixed and decided by hand (ACBS, PKDT and
  record flags whose values collide with record ids; Region[],
  Sound[].FormID and WNAM.Worldspace, FormIDs with dangling values).
  Conditions (`*Condition[].Raw`) renumber the global, the FormID
  parameters by xEdit's condition table and the Reference; navmesh door
  (NVDP) and edge (NVEX) links their FormIDs. Both lists are kept so neither
  failure is silent: an 8-hex key or raw dump in neither is counted
  (`master_space.UNCLASSIFIED`) and reported by the build, so a mod's
  new keys show what to classify. Renumbering is per record type, when the
  build reads it.
- **Plugin bytes** (`master_plugin.renumbered`, behind
  `install.source_stack` and the face fit's head parts). Each master file is
  rewritten once a run through its map: record FormIDs, FormID group labels
  (world, cell and topic children), and every subrecord FormID placed by
  `data/<game>_subrecord_formids.json`, generated from xEdit's definitions
  (`tools/generators/gen_fnv_subrecord_formids.py`, FNV and FO3, no
  subrecord left complex). Compressed records are written inflated. A union
  xEdit picks by a decider is a `select` + `cases` layout: package locations
  and targets (PLDT/PLD2/PTDT/PTD2) by their own Type field, a note's topic
  (TNAM) by its DATA type, a perk effect's DATA by PRKE and its function
  data (EPFD) by EPFT. A case never applies before its selector subrecord,
  which is what makes PERK's two DATAs exact: the 5-byte header comes before
  any PRKE. EPFD's switch of type 2 to 5 picks no FormID, so it is not
  modelled. Ownership (COED) is `owner_data`: the owner, and the value at 4
  (a global for an NPC owner, a rank for a faction), renumbered only when
  the map keeps index 0; a rank is below 2^24 or negative, so index 0 kept
  leaves every rank as is (otherwise the value is counted). Hand-set: DIAL
  INFC (xEdit also defines an unused raw copy) and REFR TNAM (a 2-byte map
  marker or a 4-byte topic: a FormID offset past the data is skipped).
  Checked over the five DLCs mapped to a moved index: ~328,000 own-range
  values moved, all naming a DLC record but 3 the DLCs author dangling
  (Dead Money INFO PNAM, Lonesome Road REGN RDID x2); a round trip is
  byte-exact. Better Brotherhood (FalloutNV.esm and the five DLCs) layers
  with no FormID collision and nothing unclassified.
- **Built FO4 masters** (`master_overrides.built_bytes`, behind
  `held_by`, `master_records` and the ragdoll poses' master lookup). The
  build reads the plugins it built earlier (`--plugin-dirs`) the same way.
  Each built DLC lists Fallout4.esm, FalloutHelpers.esl and
  FalloutNV.esm and is `03` itself; a mod on several DLCs lists them after
  FalloutNV.esm, so Honest Hearts is `04` there (one lower than before
  XDI.esm left the masters). `byte_map` from the build's
  masters, then `renumbered(..., 'fo4')` with `data/fo4_subrecord_formids.json`
  (the same generator on `wbDefinitionsFO4.pas`, `--game fo4`: 139 records,
  2,191 subrecords, 66 left complex: VMAD, PACK CNAM/PDTO/PTDA/PLDT, NAVM
  NVNM, OBTS, OMOD DATA and others). FO4's MODS/MO2S-style subrecords are one
  material swap FormID, not FO3/FNV's alternate-texture list, so the
  `alt_textures` layout is FO3/FNV only. A complex subrecord is left as is
  and counted by the build (`master FormIDs not renumbered`); on Honest
  Hearts behind Dead Money 9,488 values in 40 kinds, mostly INFO VMAD and
  PACK CNAM, which the build reads only for record ids and overrides it
  compares whole. Checked on the five built DLCs in Better Brotherhood's
  numbering: Dead Money (its index unchanged) byte-identical, the other four
  ~256,000 own-range values moved, none dangling. A DLC build's own list is
  the identity, so nothing it makes changes. Before this, `held_by` read the
  raw ids, so a mod's override of a DLC record became a copy, and
  `master_records` stopped the build.
- <a id="multi-master-scripts"></a>**Script data (VMAD)** (`Renumbering.vmad`,
  2026-11-10, not rebuilt). VMAD is complex in the table but is renumbered:
  `dangling_scripts.object_offsets`, the one VMAD walker, gives every
  object's FormID offset (properties, arrays, struct members, the fragment
  script INFO, PACK, SCEN, TERM and PERK embed, a quest's stage script, each
  alias's own object and its scripts; object format 1 holds the FormID first,
  format 2 after the alias, xEdit `wbScriptPropertyObject`). A VMAD the
  walker cannot follow is left as is and counted as `<TYPE>.VMAD (script
  data not walked)`. Before this, a master record written as the master's
  own copy (a DLC quest heading lines the mod overrides) kept the DLC's own
  `04` in its properties while the record moved to `05`-`08`: YUP had 89
  such properties on 11 quests (72 dangling, 17 bound to a Dead Money
  record), DLC Enhancements 6 on 5, ExtraGoodies 3 on 1. Checked on the
  built DLCs in YUP's numbering: 12,351 VMADs walked, none left as is,
  16,077 object FormIDs moved, each naming a record its DLC holds, those 98
  included; no measurable added time (1.8 s for the four moved DLCs either
  way). The whole-body compare now also sees a script-only match: 4 YUP
  overrides (Honest Hearts keys, VMAD the only difference) become `same as
  master` and are dropped. Still left as is and counted, with the values in
  YUP's four moved DLCs that name one of the DLC's own records: NAVM NVNM
  18,540 in 1,210, PACK PLDT 226 and PTDA 177, WEAP OBTS 319 in 75, OMOD
  DATA 91 in 57, REFR PDTO 25, PGRE NAME 25, NOTE SNAM 11, NPC_ OBTS 12 in
  6, REGN RDSA 1; none in PACK CNAM/PDTO, SCEN HTID or TERM SNAM.

- <a id="unlisted-masters"></a>**A master the source does not list** (#488).
  Seven of 117 Fallout 3 mod plugins list the Unofficial Fallout 3 Patch and
  not the DLC it is built on. `core.plugin_masters.index_order` gives such a
  DLC an index after the source's own, for scripts and records alike. The
  source cannot name its records, so the ones the patch edits are left out of
  what the build reads (`export_index._renumbered`); a reference to one inside
  a patch record maps to the DLC's converted plugin, which the build's FO4
  masters already hold (`dependent_masters`). A source that lists them all is
  numbered as before. So a build can meet a person of the patch's whose
  packages it has no record of (BLTC names Fawkes, whose first two are Broken
  Steel's): `Packages` takes the converted DLC's own. Such a person is made
  only to be named; one the mod does not edit is never written over the
  patch's.

### <a id="mod-edits"></a>A mod's edits of its masters' records (2026-12-24, issues #258 and #261, not built)

In FO3/FNV, and in FO4, two plugins holding one record do not mix: the last
one loaded wins. A converted mod must do the same to what our game and DLC
builds wrote. The trouble is that one source record becomes several of ours,
under generated ids: a line is one INFO per place it is said, a person can be
several `NPC_` records, a gun has its mods and keywords. Three
faults made a mod's edits land beside those records instead of on them.

- <a id="master-ledger-keys"></a>**A key is asked in each master's
  numbering** (`base/master_ledgers.py`, #258). A ledger key holds source
  FormIDs as the plugin that made it numbers them. Honest Hearts calls its
  own records `01xxxxxx`; YUP, listing Dead Money first, `02xxxxxx` or
  later. YUP asked with its own numbers, so a key naming a DLC record never
  matched and YUP made a copy: 3,081 copies in the shipped YUP, 2,086 of
  them identical to the DLC's record. `MasterLedgers` puts the key through
  `export_index.master_maps` (the same map as [the
  exports](#multi-master)) before each master is asked, and does not ask a
  master about a plugin it does not list. That second half matters as much:
  Dead Money's `01000800` and Honest Hearts' are different records, so an
  unmapped match could also be the wrong DLC's. A DLC has one master, so its
  map changes nothing. The ids a mod's old copies had are given up: saves
  made with a mod on several DLCs lose what hangs on those copies.
- <a id="master-ledger-case"></a>**A conversation's key is asked in any
  case** (`MasterLedgers.spelled`, #579). FNV names ignore case. Into the
  Deep's scripts write `StartConversation player greeting` where New Vegas's
  write `GREETING`, so the scene's key, `SCEN TES4Talk_greeting`, matched
  nothing and the mod reserved an id of its own. The conversation builder
  then put the greeting in New Vegas's scene, as it should, and nothing was
  ever written under the reserved id: 5 references to a missing record, and
  the boss's intercom, the water treatment intercom, the mad doctor and the
  clinic started no conversation. None of the 241 conversation keys in the
  shipped ledgers differs from a master's only by case, so no id moves.
- <a id="plugin-own-records"></a>**A record every plugin has its own of**
  (`LedgerWriter.own_formid`). The [run-time list adds](#dlc-lists) quest
  and perks, the condition and Ammo Type rows, the challenges' quest, the
  companion wheel's table, the Say Once quest, the
  [random chats' node](fo4_pipeline.md#actor-dialogue-node) and the
  [quest item releases](fo4_pipeline.md#quest-item-releases) are keyed the same in every
  plugin (`quest`, `plugin rows`, `table`). A mod asked its masters first
  and got Dead Money's, so it overrode the DLC's quest with its own and the
  DLC's entries were gone. These no longer ask.
- **What a mod's edit reaches** (`spike/held_keys.py`, #261).
  [`drop_unchanged`](#dlc-dialogue) takes out a master record that changed
  without the mod holding it, since our own code may have changed between
  builds. It only knew the 1:1 records, so an edited person kept the game's
  generated `NPC_`. `Holds` says a generated record is the mod's edit when
  its ledger key names a record the mod holds, by FormID or EditorID;
  `writer.edited` keeps those through the prune.

- <a id="mod-settings"></a>**A mod's game settings**
  (`spike/setting_edits.py`, #405). Many source settings have no Fallout 4
  setting of their own, so the game build works their values into its own
  records. A mod holds only the setting, so the records made again from it
  were dropped as changed by the build alone, and the Hardcore quest was not
  made again at all: every such setting of a mod was lost. `changed` compares
  what a record is made from under the mod's settings with the same under its
  masters' (`master_settings`), and the maker holds the record when they
  differ. Covered: the carried Fallout 4 settings and the sneaking speeds
  (`combat_feel.write_settings`), kill XP and Force Lock on the skill gates
  perk, the player's Health and speed ability with the health gap scripts
  read (`new_game.player_edits`), Hardcore's rates and stages, and the combat
  rules perk with the two abilities it lends: derived stats (armor and weapon
  speed penalties, resistances) and radiation sickness (`CombatPerk.write`),
  and the karma, infamy, disposition and Speech numbers of the standings
  quest (`Standings._numbers`). The Health
  ability and settings must move together: with JSawyer's Endurance mult 10
  on the setting alone, a new character would have 50 Health less.
  Not covered: what `FNV_NewGame` hands to scripts (damage floor and DR cap,
  V.A.T.S. cap, pick XP), since a mod's build does not make that quest.

**Lines** (`spike/line_edits.py`). A mod's build has no scenes for the game's
menus, so an edited line can not simply be built again. Each master INFO
saying the line (found by its ledger key, `INFO <line> <part> at <place>`) is
taken as built, and only what the edit changes is replaced: the texts, the
line's own conditions, the result script, the flags, the prompt, where the
talk goes on. What the master's build added for the place (a scene's test, a
Say Once marker, the links) stays. What changed is found by converting the
line twice, as its masters last held it (`living`, with the quest conditions
the last master has) and as the mod does.

- **A line leading elsewhere** starts the scene of the new step: the
  master's when a master plays that step (`spike/master_talk.py`), else one
  the mod builds with the masters' lines in it.
- **A deleted line** keeps its INFO with a first condition that never passes
  (`GetRandomPercent < 0`), taken off again if a later mod restores the
  line. Fallout 4's own DLC delete placed references, cells and navmeshes of
  the game but never an INFO.
- **A renamed topic or prompt** renames the master's options of it.
- **A changed skill check** (#262) rewrites the `[Speech 50]` tag baked in the
  answer and its option (`LineEdits.labels`), and the script counting it.
- **A quest's dialogue conditions** close each of its lines, so a plugin that
  changes them changes every line of that quest its masters hold
  (`LineEdits._retested`), not only those it holds itself. A DLC does this too
  (Old World Blues on `GenericFeralGhoul`), so a mod compares with the quest
  as the last master has it.
- <a id="edited-checks"></a>**An answer whose skill check changes** gets a row in the mod's own links
  file (`LineEdits._checks`): the menu DLL writes the number from that row, not
  from the prompt, so the master's row would win over the edited prompt
  (`[Intelligence 5]` for YUP's 6). 27 lines in YUP, 1 in Better Brotherhood.
  The DLL reads the files by name, so a mod sorting before its master
  (`Better Brotherhood` before `FalloutNV`) still shows the master's number (#623).
- <a id="line-script-copies"></a>**A line whose own script copy has more properties** (#982, 2027-01-01,
  not built) gets the mod's property list, its source changed or not (`LineEdits._relinked`,
  `ScriptLinks.line_adds`). The mod ships a converted copy of the script of every line it holds, and that
  copy can need a property the master's does not. The record kept the master's list, so about 80 lines of the
  Unofficial Fallout 3 Patch never set the mirror of the variable they count in: Three Dog's news, Vault
  101's radio, the demerits.
- <a id="moved-lines"></a>**A line moved to another topic** is said there by an INFO of the mod's own,
  so the master's INFO at the old place gets the never-passing condition. It
  stays where the mod's build still says it, and wherever the new place's
  line could not be made. An answer is keyed by its line alone, so a moved one
  adds its new topic to the key (`moved_lines`). Without that it got the
  master's id back and went to the old topic again: 7 of the 19 lines the
  Unofficial Fallout 3 Patch moves, which left its two new Republic of Dave
  election topics (`06003ACC`, `06003ACD`) with no answer, and 1 in YUP.
- The mod's quest override holds only the edited INFOs, under the master's
  quest and topic. An override keeps its place in the topic
  ([order](research/fo4_dialogue_robustness.md#pairing)).

<a id="master-condition-forms"></a>**Conditions naming what only a master
built** (`spike/master_forms.py`). A build maps the forms it makes, so a line
testing a voice type, an activator, a quest or a quest variable's mirror that
the mod does not make read as never true and was left out: 961 of YUP's
edited conditions. Every form a line's conditions name is now looked up in
the built masters too. A DLC quest's variables have no mirror; its lines read
them from the quest's script with `GetVMQuestVariable`, 895 times in Dead
Money and 1,114 in Broken Steel, and no line is left out for it.

Measured by building only the dialogue in memory, nothing written
(2026-12-24):

| | Before | After |
|---|---|---|
| YUP: overrides of master INFOs | 80 | 7,162 |
| YUP: own INFOs repeating a master's line | 470 | 232, each at a place no master made |
| YUP: `NPC_` overrides kept | - | 393 |
| YUPDate: INFO overrides | 0 | 29 |
| YUPDate: `NPC_` overrides | 0 | 32 |

Of YUP's edited lines, 6,646 INFOs changed, 432 options were reworded and
2,314 INFOs came out the same (the edit is to another part of a split line,
or a field with no place in FO4). 21 kept the master's conditions because
the mod's do not convert.

<a id="edits-inside"></a>**An edit the mod does not hold the user of**
(`spike/edits_inside.py`, #262 and #286). Two kinds of edit were still
dropped:

- **A record we write inside another one.** Our build writes an enchantment's
  effects into each gun's own on-hit enchantment, and an ammo effect into the
  round's mod. In FO3/FNV a mod changing the enchantment changes every gun on
  it. `Edits.carriers` follows those fields (`CARRIES`) from the records the
  mod changes to the master records it does not hold, and `Holds` and
  `builder.held` count these as the mod's edit too. Only the records written
  under their names: a gun firing a changed projectile is made again
  (`shooters`) so the projectile's copy is, but stays the master's.
- **A record made only when something uses it.** A package is made with its
  actor, a water type with its cell, a message with the script showing it. A
  mod editing just that record reached no maker. `remake` makes messages,
  packages, leveled actor lists, spells, combat styles, water types and
  explosions again, each only where a built master made it.

Only an edit that says something else counts: YUP holds many records just as
the game does.

The mod needs an export from 2026-12-26 or later: an older one has no name for a
master's magic effect ([why](../commentary/fo3fnv_export_records.md#master-effects)),
and an enchantment, spell or chem left nameless that way is not taken as an edit.

Not covered: an edited idle (YUP has 4; each sits in a tree of ambient idles
that a single remade one would break), and a region's areas.

### <a id="changed-scripts"></a>A mod's changed scripts (#259, reworked 2026-12-25, not played)

A mod that changes a master's SCPT ships its conversion under the
master's name (`FALLOUTNV_...`), so its `.pex` wins in game, on every
record attaching the script. In FO3/FNV the script holds its own
references. In Fallout 4 they are on the record, and the record that wins
is often not this mod's: the master's, or another mod's copy filled for
the master's version. A link only the changed version has then reads None,
and one it dropped logs "script no longer contains that property".

- YUP's `VCG01RemoveDocCarebearModeTriggerSCRIPT` gates the eye-adjust
  flash outside Doc Mitchell's house on `GameHour`, which FalloutNV.esm's
  trigger does not fill (seen 2026-11-12).
- Goodies carries its own copy of quest `VNPCFollowers`, filled for New
  Vegas' script. YUP's newer script ran on it without `VFSSimonREF` and
  `Ammo5mmRobot`: 122 `Cannot call SimonSearched() on a None object`
  (seen 2026-12-24).

Until 2026-12-25 a mod's build wrote an override of every master record
attaching such a script (885 in YUP) with that script's entry refilled.
That mended the first case only, as a build cannot see the mods beside it,
and each override could undo another mod's edit of the same record.

**Now the script holds what the records can't** (`spike/script_links.py`,
every dependent build, DLC included). Against the last master holding the
script:

- A link only the plugin's version declares becomes a read-only property
  that returns `Game.GetFormFromFile(<id>, "<file>")`, as
  [topics](fo4_pipeline.md#topic-lookup) already do. The call runs in the
  script's own time slice (registered `SetCallableFromTasklets`, true, at
  1.11.240 `0x1124dab`), so it costs no frame. It reaches saves that
  already ran the script.
- <a id="injected-quests"></a>A quest the build can't find is looked up by
  editor name, `F3NV_Extender.QuestNamed("FNV_<EditorID>")` (2026-12-26, not
  built). Each courier pack defines its quest and script in FalloutNV.esm's id
  range, not its own, and Agua Fria changes the scripts with no pack as a
  master. Its `StopQuest VPreorderCaravan` read None: the four quests ran all
  game, 541 errors in 14 minutes
  ([#398](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/398)). The name
  finds the quest in whichever plugin holds it, and None without one. Of 37
  exports, 44 records are defined in a master's range this way.
- A link both declare is filled by whichever record wins, as before.
- A link it dropped stays declared, unused, so the records that fill it
  bind without a warning.
- A master's script the mod doesn't change, but that reads a variable of an
  object the mod gives another script, is converted into the mod too
  ([rescripted readers](../commentary/script_convert.md#rescripted-readers)).
- No record is written for the script, and the plugin's own records don't
  fill the new links either. A plugin on top of this one that changes the
  script again finds those links unfilled, and looks them up too.
- `ScriptLinks.find` asks for the forms once the build knows its names,
  before any record is made: a talk's scene or an item with its mesh is
  made because a script names it. `write` puts the links in the plugin's
  converted scripts just before the compile, and the replay manifest keeps
  them (`links`), so a [scripts replay](#scripts-replay) and a
  [hotfix](fo4_hotfix.md) give a script converted again the same ones
  (`relink`).

Every changed script is compiled now. Before, one whose links were the
same joined the compile only when the plugin held a record attaching it:
the installed YUP lacks 132 of its 372 such scripts, YUPDate 5 of 12, so
the master's unfixed version ran.

**Measured** (2026-12-25, converted scripts and installed builds):

| Plugin | Master scripts changed | Adding links | Dropping links |
|---|---|---|---|
| YUP | 889 | 471 | 172 |
| YUPDate | 112 | 75 | 74 |
| JSawyer Ultimate | 16 | 9 | 5 |
| Agua Fria | 13 | 11 | 2 |
| Essential DLC Enhancements | 7 | 7 | 3 |
| Dead Money | 5 | 2 | 3 |
| Honest Hearts, Old World Blues | 1 each | 1 each | 1, 0 |

Records of one plugin that attach a script another changes, with neither a
master of the other: YUPDate beside YUP 75, JSawyer beside YUP 41,
Essential DLC Enhancements beside YUP 20, The Living Desert beside YUP 6,
and Dead Money's crafting oven beside Honest Hearts' campfire script.

YUP's links found with the build's own code on scratch copies: 1,404
looked up, 73 with no form (the installed build fills 32 of them, 28 are
empty there too, 13 are on scripts no record of it attaches). Of the links
on scripts its installed records attach, 1,126 name the form the records hold; the 88 others are items,
which the check stood in ids for, and 4 topics that read old master
scripts. All 890 changed scripts compile (8 s).

**Census (2026-11-12, exports in `export/`, built masters in the MO2 mods
folder).** Master SCPTs each mod overrides; master records attaching them,
by SCRI in the layered export, with how many the mod does not hold itself:

| Source | SCPT overrides | Attaching records (not held) |
|---|---|---|
| YUP - Base Game + All DLC | 890 | 1,255 (1,024): ACTI 349 (346), NPC_ 381 (252), CREA 182 (145), QUST 117 (88), DOOR 73 (72), MISC 64 (52), ARMO 44 (37), CONT 16 (15), WEAP 10 (1), TACT 6 (6), TERM 5 (3), KEYM 3 (3), CHAL 2 (2), ALCH 1 (0), FURN 1 (1), LIGH 1 (1) |
| JSawyer Ultimate | 16 | 14 (9): QUST 11 (6), ACTI 2 (2), TACT 1 (1) |
| Agua Fria | 13 | 8 (8): QUST 6, ACTI 2 |
| Essential DLC Enhancements | 7 | 7 (7): ACTI 5, DOOR 1, WEAP 1 |
| Dead Money | 5 | 17 (10): CHAL 13 (6), NPC_ 2 (2), ACTI 1 (1), QUST 1 (1) |
| NVBII | 2 | 7 (6): NPC_ 6 (5), ACTI 1 (1) |
| Old World Blues | 2 | 1 (1): ACTI |
| ClassicPack | 2 | 2 (0): QUST |
| Honest Hearts | 1 | 7 (4): ACTI |
| Russell, The Living Desert | 1 each | 1 (1) each: NPC_, ACTI |
| Caravan, Mercenary, Tribal packs; Master Build | 1 each | 1 (0) each: QUST |

The other 15 exported sources override no master SCPT. In FO4 terms a
scan of YUP's built masters (2.0 s) finds 1,488 records whose VMAD attaches
one of its 890 scripts: NPC_ 453, MISC 388, ACTI 339, QUST 107, DOOR 95,
ARMO 42, MGEF 29, CONT 16, TACT 6, TERM 5, WEAP 4, KEYM 3, FURN 1 (a
creature is an NPC_ there). Those records attach 829 of the 890
scripts; 474 of them declare a different property list (ignoring case)
than the master's conversion.

### <a id="edited-cells"></a>Edited cells outside the region (built 2026-11-10, not played)

A build places only the references of the cells it covers, and a DLC's
`--region` was picked around its entrance. Edits it makes elsewhere in its
master's worldspace were left out: Old World Blues swaps 46 skeletons to
SkeletonTorsoNaked across about 25 cells (12 at Boulder City 13,5) and moves
a deck of cards; none were built (0 of 47 in its plugin). Lonesome Road's
left-out cells hold no references, only a reordered region list.

So a source with masters builds every grid cell it holds itself, its own and
its overrides (`run.edited_grids`), not the persistent cell. A masterless
plugin adds none: the base game's build is unchanged. An added cell is built like one in the region; its references
that match the master's are dropped as unchanged overrides
(`master_overrides.drop_unchanged`).

Checked on the rebuilt Old World Blues (2026-11-10): 47 of 47 of those
references are in its plugin.

**Persistent references, later worldspaces and interiors (2026-11-14).**
Once an add-on's region shrank to one edited cell
([one-cell scope](fo4_gui.md#addon-cells)), three of its edits fell out of
the build, found by an audit of the real exports:

- *Its references in a worldspace's persistent cell.* `Exterior` keeps a
  persistent reference only if its grid cell is built, and edited cells left
  the persistent cell out. 288 NVBII spawn markers, Russell's colony enable
  parent and 34 YUP patrol points were dropped; The Living Desert lost
  2,076. `run.edited_grids` now adds the grid cell each of the add-on's own
  persistent references stands in (`exterior.grid_of`).
- *Worldspaces after the first.* They were built whole, so a persistent
  marker in a small master worldspace (NVBI's one in WastelandNVmini) would
  have built all of it. A later master worldspace is now built only in its
  edited cells; a worldspace the add-on makes itself, and every worldspace
  of a masterless build, is still built whole.
- *Its interiors.* An interior was built only if a door or script from the
  built cells reached it. NVBII holds 117 interiors with its own references;
  the one-cell scope built 48 of them, and the old box 87. Every interior a
  plugin with masters holds is now a seed of the scope
  (`interiors.edited_interiors`), so all of them are built.

**Worked out by the build (2027-01-01).** The app used to put these worldspaces
in the build's arguments, and a [replay](#replay) takes its plugin's last
arguments, so a mod kept the scope of its first build. New Vegas Bounties III's
named 4 worldspaces and a box of 2,030 cells from before the rules above: the 5
references its quests use in FreesideWorld, TheStripWorldNew and WastelandNVmini
were never built. The build now works the scope out itself (`run.addon_worlds`)
and a source with masters ignores `--world`, `--region` and `--whole`, so an old
command builds what today's would. Of 47 built plugins only that one's scope
changes.

### <a id="asset-overlays"></a>Asset overlays (built 2026-11-10, not played)

A texture or mesh replacer with no plugin (NVTUP; NVMIM's meshes) changes
files the built plugins already ship, so no mod build picks it up.
`fo4_import.pipeline.overlay` converts it into a folder of its own. In the app
it is the [Texture packs screen](fo4_gui.md#texture-packs), one folder per game
(`F3NV FNV - Texture Packs`):

- The replacer's folders go first in every source-file lookup
  (`export_index.export_file`, through `F3NV_OVERLAYS`, which worker
  processes inherit). The mesh cache keys on the source bytes and texture
  stamps, so an overlay file is a new entry, never the base one.
- A replacer is a folder with `textures` or `meshes` in it, or in its `Data`
  folder, and any `.bsa` beside them ([archives](#pack-archives)). With several,
  a later one wins, file by file.
- Only files a named built plugin ships are converted (its
  `<plugin>.files.txt` and Textures archive record): textures copied to
  their FO4 path, a replaced normal map's specular maps derived again, and
  meshes shipped under their plain or load-door name converted with their
  materials and collision, and clothes and headgear
  [fitted to the body](#worn-replacers). Meshes shipped only as another variant
  (a posed weapon, a prop, a terminal, a creature part, clothes lying on the
  ground as `_ground`) stay as built.
- Ground whose new normal map has no shine mask (DXT1) gets the same dim, even
  shine map a build gives it (`exterior.ground_specs`, #323).
- A pack's height map (`x_p.dds`) goes into the shine map of the texture beside
  it, or a new one its material then names. `--height-maps` does that with the
  game's own height maps, with or without a pack
  ([height maps](fo4_shader_mods.md#height)).
- The folder gets an empty ESL with the built plugins as masters, so it
  loads after them, and its own Textures and Main archives.
- A mesh's bounds (OBND) stay the base record's.
- A texture showing [the other game's picture](#other-picture) is left out.
- A run drops what the last one made and this one did not: textures by
  `pack_textures`, meshes and materials by the overlay's own
  `<name>.esl.files.txt` (`stale_files.prune`). An overlay built before that
  list existed keeps its old meshes.
- [build_plan](#build-plan) rebuilds it when a file or folder of a pack, an
  archive, or a game's list of shipped files changed. One whose pack folder is
  gone cannot be rebuilt, so the plan leaves it out and says so, and the games'
  own rebuild goes on.

#### <a id="worn-replacers"></a>Worn clothes and headgear

**Code:** `fo4_import/pipeline/overlay_worn.py`.

A build writes a worn model fitted to FO4's body or head, not as converted:

| Shipped as | What it is |
|---|---|
| `<model>_worn_<slots>[_female\|_child].nif` | Headgear on that head |
| `<model>[_whole][_female]_1stperson.nif` | An outfit in first person |
| the same name without `_1stperson` | That outfit in third person; a man's is at the model's own path |

- A pack's model is fitted by the build's own code (`ItemMeshes`) at each of
  those paths the plugin ships. Before #980 an overlay put the plain converted
  mesh, with no FO4 bones, at the outfit's own path.
- The women's body is the one the plugin was built for: its stamp's
  `--mod-sources` settings (`player_body.choose`).
- A model that cannot be worn as shipped is left out whole and printed: an
  outfit with no bones, headgear off the head, or rigid headgear with no `.egm`
  (whether FNV hangs that one from the head bone is in the records, which an
  overlay does not read).
- Stays as built: a hat baked into an NPC's own head (`own_heads`), and a
  material swap whose material the pack's model does not have.

#### <a id="pack-archives"></a>A pack's archives

**Code:** `fo4_import/pipeline/texture_packs.py` (`open_pack`, `unpack`).

- The reader is the export's (`bsa_extract.iter_bsa`).
- A loose file wins over the pack's own archives, and a later-named archive over
  an earlier one, as in a mod's import.
- Only what the named built plugins ship is unpacked, and only what no loose
  file holds, plus the textures the pack's own converted meshes name.
- It goes into a temporary folder under `output/fo4_cache`, deleted when the run
  ends. The files get the archive's date, so an unchanged archive gives a texture
  the same signature and it is not converted twice.

#### <a id="other-picture"></a>A path with another picture in the other game

**Code:** `texture_packs.other_pictures`.

Fallout 3 and New Vegas use the same paths, and a few hold different pictures.
A pack made for one game, put over the other, would bring the wrong one. So for
each texture the overlay asks two things:

1. **Do the two games' originals differ?** Both exports are read, shrunk to 32 by
   32, and compared. A mean color difference of 6 or more (of 255), both as they
   are and in what their alpha shows, is another picture. This says nothing about
   the pack, so where the games agree a repainted texture is never at risk.
2. **Only where they differ, is the pack's the other game's picture?** It is left
   out, and named in the log, when it is within 3 of the other game's original and
   under half as far from it as from ours. Anything else stays, so a repainted
   texture is never taken for the other game's. A premultiplied pack is compared
   with the originals times their alpha too.

Measured on the exports of both games with their DLC, 6,029 shared paths:

- 5,985 pairs differ in bytes, nearly all by compression alone: 5,414 by less than
  1. Interface images and fonts aside, 23 pairs are different pictures; they
  differ by 7.4 or more in what shows, and the nearest pair that is not one by 4.9.
- Alpha matters. `architecture/urban/utilitypole01.dds`, `dirt01.dds`,
  `streetlitter01.dds` and `furniture/navalchair02.dds` differ by 22 to 58, but
  only in the color under clear alpha; what shows is the same. They stay.
- NVTUP 2.0 replaces 2,291 textures Fallout 3 and its DLC ship. 15 are left out:
  10 in Fallout3.esm (pre-war clothes, a vault suit numbered 34 for 101, rubble,
  LOD sheets, a pine), 1 in Anchorage, 3 in BrokenSteel, 1 in PointLookout. Each
  was looked at beside both originals. Over New Vegas and its four story DLC, none
  is left out of 10,520. The check takes about 6 s for Fallout3.esm.
- Nine repaints (darker, brighter, gray, warm, cold, channels swapped, more
  contrast, inverted, flat gray) of each game's own originals at the differing
  paths: 0 of 414 are left out.

A pack made for the other game that also repaints one of those paths is kept,
since nothing tells it from a repaint of ours.

**Without the other game's export** there is nothing to compare, so every texture
is kept and the log says no check was made. Guessing from this game's original
alone would throw out repainted textures. Exporting the other game later does not
make the overlay stale: change the pack list, or delete the overlay's folder, to
have it checked.

NVTUP 2.0 holds 13,455 textures and no normal maps; 3,516 replace textures
FalloutNV.esm ships (12.8 GB against 1.1 GB). Its 6,357 face and body
textures are unused: FO4 faces come from the CK
([facegen plan](fo4_facegen_plan.md#phase-3)).

#### <a id="premultiplied-replacers"></a>Premultiplied replacer textures

**Code:** `fo4_import/base/premultiplied.py`, called from
`spike/statics.copy_texture`.

NVTUP 2.0 saved its textures premultiplied: color already multiplied by
alpha, so black wherever alpha is clear. FNV and FO4 both read diffuse color
as is, so an opaque material shows that black. Doc Mitchell's house
(`architecture/westside/craftsmanhomea.nif`, no NiAlphaProperty on any
shape) shows black boards across its siding: `craftsmansiding.dds` keeps an
alpha mask for alpha-tested ruins, and vanilla has wood under it. Measured
against vanilla, the NVTUP color divided by vanilla's follows alpha: 0.02 at
alpha 0, 0.16 below 32, 0.55 at 96 to 160, 0.79 at 160 to 224, 1.0 when
solid. The `apartmentpre01dcl` decal is the same: 0.00 at alpha 0. An
alpha-blended decal drawn from premultiplied color gets dark edges.

A texture that replaces one an earlier layer holds (an overlay over the
export, a plugin over its master; `export_index.replaced_file`) is tested
against it at the replacer's size. The test uses texels where the replacer's
alpha is not solid (224 or below) and the replaced color is lit (above 24).
Over them it asks which is nearer the replacer's mean color: the replaced
color times alpha (premultiplied), or the replaced color itself (straight).
The replaced color is first scaled to match where solid. At least 1% of
texels must qualify. A fixed darkness cutoff missed textures whose clear
areas are thin lines: there, DXT blocks average the black with the wood next
to it.

The mend writes `replacer + (1 - alpha) * replaced` (the replaced color
resampled to the replacer's size). This is exact where alpha is 0 or 1, and
between them it takes the replaced texture as the true color. Alpha is
unchanged. `encode_dds` filters color and alpha separately for the mips.
Pillow's RGBA resize premultiplies, which would put the black back in the
lower mips. A mend costs about 0.75 s for a 2048 texture, and a kept
texture's test about 0.07 s, so the overlay runs its texture writes in a
process pool (`ba2_pack.write_later`). Encoding with separate color and alpha
filtering changes the code identity of the work-cached maps that use
`encode_dds` (glow maps, object-LOD atlases, reframed maps), so they are made
again once.

Census (2026-11-10): NVTUP 2.0 and NVMIM's textures against the six NV
exports. Of 13,532 that have an alpha channel and replace an exported
texture, 1,557 test premultiplied. 845 of them are among the 4,641 the built
FNV and DLC plugins ship, so the overlay converts them. Most are alpha
cutouts and blended layers: tree and plant leaves, effects, graffiti and
signs, headgear, ruined walls. Spot checks of flagged textures show the
color-to-vanilla ratio rising with alpha band by band (about 0.1, 0.3, 0.55,
0.8, 1.0). The cases that change verdict between rules are DLC Pip-Boy
icons, whose edges are darker at low alpha and brighter in mid alpha. Either
verdict leaves them close to vanilla.

## <a id="mods"></a>Part B: mod patch plugins

Today a replacement (an FO4 mod's gun, creature or outfit standing in for
FNV's) makes that mod a master of the game plugin, and in `item` mode
references point straight at the mod's record. Adding or removing a mod
rebuilds the whole game and moves references.

**The proxy rule.** The game plugin always has its own record for every
FNV form it converts, on the built-in stand-in (Fallout4.esm), and every
reference points at that record. A replacement never repoints references;
it overrides the proxy:

| Kind | The patch's override of our record |
|---|---|
| NPC or creature | TPLT to the mod's actor, with the template flags that take its traits and model |
| Weapon, armor, item | The mod record's model, data and parts (its OMODs are the mod's, so the mod is the patch's master) |
| Leveled list | Entries swapped where the table says |

A patch plugin holds those overrides for one source (or one combined
patch), with masters: the game plugin, the DLC it touches, the mod.
Building it reads the game build's ledger and the mod, not FNV's whole
export, so it takes seconds. The app's Replacements screen writes the
table as now and builds the patch; Required mods lists the patches' masters.

The pure build stays what ships; the patches are the user's. Mod authors
patch against the game plugin as against any master.

## <a id="rules"></a>Part C: the rules plugin

What goes in: records our systems make that no FNV record owns and no
game record must name back. The combat rules perk, `FNV_PlayerRules`, the
game settings (`GMST`), the skill gates perk, the type keywords (their
FNV names are keys, not records). Game records name them (an NPC's perk
list, a weapon's keywords), which is the allowed direction. What stays:
anything naming FNV content (the new-game quest names VCG00; the character
rules quest names FNV's perk list; aim models and projectile copies belong
to their guns).

An ESL holds 4,095 records in FO4 (object ids 0x001 to 0xFFF with a master;
[light plugins](research/fo4_light_plugins.md#rules)); the
candidates are a few hundred. Build it with the game plugin's build at
first; the gain is a separate rules-only build of seconds. Measure first
whether [incremental records](#incremental) already make a rules change a
short rebuild; if so, skip this part.

## <a id="incremental"></a>Part D: incremental records

### <a id="files-after-records"></a>Files after records

A record may ask for a sound or a mesh at any time: the sound joins `builder.sounds.jobs`, and a mesh
with Havok input is held in memory. The `collision` and `sounds` stages write those files. So they run after
the last stage that makes records (`build_finish._lists`), just before the plugin is written. A record step
added to the end of a build goes above them (`tests/test_fo4_finish_order.py`).

Until #760 they ran first, and what a later step asked for never got its file:
- **Idle and furniture clips** (`_lists`): 58 sounds, 189 files, missing in the 2026-12-29 builds. 158 are
  FalloutNV.esm's, 25 Fallout3.esm's, 6 BrokenSteel.esm's: writing on a blackboard, tending bar, smoking,
  dealing cards, repairing a wall, sitting down on a stool, Liberty Prime's steps.
- **ScriptRunner scripts** (`_closing_records`): the menu, hacking and Pip-Boy sounds a mod's start-up script
  plays, which FalloutNV.esm's build leaves out as nothing there uses them.
- A mesh first asked for there would have had no file at all. None is missing in the installed builds.

Each mesh goes through that pass once: a second one takes our own physics for Havok input it cannot read and
removes it. So no record step finishes its own mesh (the idle props did, when they came after the pass; six of
them have Havok: New Vegas 2, Fallout 3, Dead Money, Broken Steel and Zeta 1 each).

The order of the records did not change, so no plugin byte or FormID does. The held meshes now stay in memory
through the script compile: about 0.3 GB, well below the peak of a whole build, which is in `worlds`.

### <a id="stage-times"></a>Stage times (built 2026-10-31)

A build prints `stage <name>: <s>` lines before its total
(`pipeline/stage_timer.py`). Each stage counts its own time only: a stage
run inside another is taken out of the outer one, so the lines add up to
the build less the mesh cache step printed before them. Stages are the
makers in `spike/cell.py` and the end of the build in
`spike/build_finish.py`. Base forms and items are charged by record type
wherever they are first made (`base NPC_`, `item WEAP`), as a base is made
on first request by whichever stage asks; those lines are what phase 6
caches. Export files read for the first time are charged to the stage that
read them. Since 2026-11-12 the mesh cache step is a stage too, and each line
carries the stage's peak memory ([memory per stage](fo4_build_resources.md#stage-memory)).

**Measured, whole map, 2026-10-31** (3,023 s; meshes cached, 0 scripts
changed): the Creation Kit's own-rig animation data 1,231 s (the plugin
write itself 4 s; next build, 2,862 s in all), item WEAP 440, people 229,
worlds 183, voice 167, quests 165, script compile 143, assets 81, base STAT
74, collision 72, sounds 69, closing records 31, item ARMO 28, quest scope
23, the rest under 12 each. Item WEAP is mostly gun clips: 86 guns on FNV
clips at about 8–9 s each, retargeted and written again every build
(only the decoded FNV clips are cached; profile of two guns). The
108-minute build earlier that day was the first after gun-code edits.

**Profile of a whole-map rebuild (cProfile, 2026-10-31,** a scratch copy of
the data folder and its staging; profiled times, the whole build 2,147 s
against 2,862 s unprofiled the run before). The hot spots, by what fixing
each would save:
- *Dialogue options:* `conversation._option` 221 s over 10,513 calls,
  under `talk` (148 s) and `_greetings` (109 s): a rescan per option.
- *Land layers:* `land_layers.blend_borders` 218 s and `limit_textures` 65 s
  of the worlds stage's 314 s, per-texel Python (182 M `numpy.zeros`, 88 M
  `sum` calls).
- *Script names:* `attach.named_lower` 231 s (1.1 billion `str.lower`
  calls), the lower-cased name map rebuilt on each of 76,467 calls from
  `properties` and `mirror_global`.
- *Own rigs rebuilt every build:* `creatures._own_rig` 159 s (bodies
  105 s, skeleton NIFs through Elric 22 s, clips 18 s) with nothing changed.
- *File reads:* 261,521 opens at about 1.4 ms each (345 s): work-cache
  lookups 156 s (31,969 reads), `elric_cache.write_new` reading each target
  back to compare 64 s, the compile's source and header hashes 78 s,
  `script.with_types` re-reading every script 48 s.
- *Voice:* `voice.convert` 120 s writing nothing: 9 recordings fail every
  build and are tried again (about 13 s each).
- *Not a rebuild cost:* the CK's 220 s of polling (`creation_kit.run`) was
  the scratch copy missing its animation-data key; a real rebuild skips it.
  Caprica compiled all 13,523 scripts; `FormIDs from a counted key: 0`.

**Fixed from it (2026-10-31; none changes a record):**
- *Script names:* `attach.NameMap` keeps the lower-case index as names are
  set, the last spelling in insertion order winning as the rebuild did
  (checked against it over 2,000 random changes). This was also most of the
  dialogue time: `_option`'s cost was filling each line's script properties.
- *Land layers:* `blend_borders` makes a texture's zero array only when it
  is missing (`setdefault` built one per call), `limit_textures` sums each
  texture's shares once. Byte-identical on 625 WastelandNV cells, 3.8 s to
  2.8 s. The rest is the per-vertex average; vectorizing it has to keep the
  order textures join a quadrant (ties in kept_textures follow it), so it
  was left.
- *Voice:* `voice.convert_new` records each job that fails
  (`<staging>/VoiceFailed/<plugin>.json`, by destination, source and
  transcript hashes) and does not try it again until one changes.
- *Compile:* `fo4_import.base.file_stamps.Stamps` keeps the sources' hashes,
  declarations and words, the headers' declarations, Caprica's header digest and
  `with_types`' named types by file size and time; memos in
  `output/fo4_cache/compile_stamps` and beside the script stage, not in the
  deployed Scripts folder. The headers' memo is one per header folder,
  shared by every plugin importing it
  ([a master's changed scripts](fo4_pipeline.md#header-declarations)).
- *Own rigs:* a body (`rig_body`) and a skeleton.nif with its ragdoll bones
  (`rig_skeleton_nif`, the Elric run) are work-cache entries keyed by their
  FNV meshes, bones, body name and fire nodes; a body's textures are FNV's
  export, not keyed.
- *Not changed:* `elric_cache.write_new` reading each target to compare, and
  the work-cache reads, need a memo shared by the mesh pool's processes.

**The two caches built from it (2026-10-31):**
- *Gun clips* (`GunClips.convert`): each gun's conversion is a work-cache
  entry (site `gun_clips`, code tag of `havok.gun_clips`) keyed on the WEAP
  fields it reads, its keywords and the gun's own for each, the FNV NIF's
  bytes, the receiver, placement and surfaces (pickled: numpy's repr
  elides big arrays), and a hash of the FNV first-person clip folder (6 MB,
  read once a run). The value is the result, the entries the gun adds to
  the subgraph race, and every clip and AnimTextData file it wrote; a hit
  writes them again through `elric_cache.write_new` (touched when the same,
  so `stale_files` keeps them). Two guns through `gun_quick_convert`: 18.7 s,
  then 7.0 s.
- *The Creation Kit's animation data* (`anim_info.generate`, removed
  2026-11-11: the build writes it, [ours](research/anim_text_data.md#ours)): skipped when
  `inputs_key` matches the last run's (`<plugin>.animinfo.key`) and every
  file it listed is still there. The key hashes the plugin's RACE, IDLE,
  MOVT, KYWD and AACT records and every file under the data folder's
  `Meshes/Actors` (4,161 files, 50 MB), with the CK's arguments. Its output
  (17,892 files) covers the gun subgraph race too, so a gun-clip change
  still reruns it; a fix elsewhere does not. The key is the list of its
  5,071 inputs, one hash each (0.7 s), kept as `<plugin>.animinfo.key`; a
  rerun prints which inputs changed and which listed files went missing.
  The second whole-map build with the key still reran (434 s) with no
  input list yet to tell why; the rig graphs and skeleton NIFs differ from
  an older build's (2 and 4,814 bytes for the gecko's), not yet shown to
  differ build to build.

<a id="stage-profile"></a>**Profiling one stage (2026-11-12).** Set
`F3NV_PROFILE_STAGES` to stage names as the `stage` lines print them,
comma-separated (`worlds` or `worlds,item WEAP`), and those stages run under
cProfile in that build. `stage_timer` writes `temp/stage_profiles/<stage>.prof`
(open it with `pstats`) and `<stage>.txt`, the top 40 functions by own time
and by cumulative time. Every call of the stage in one build adds to the
same file; the next build replaces it. Nested stages run inside the profile
too, so their functions appear in it while the `stage` lines still charge
them to themselves. Only the main process is profiled, not pool workers,
and cProfile slows Python-heavy code, so compare shares within one profile,
not times against an unprofiled build. With the variable unset, nothing is
profiled.

### <a id="shared-state"></a>Shared state a unit touches (survey, 2026-10-31)

What a unit writes that other units or the end of the build read, from a
read of `fo4_import` (the points marked V were checked against the code
a second time). Each needs one of:
**journal** (record and replay), **after assembly** (rebuild from the
written records at the end), **always run** (setup the units depend on).

- **Memos write records (V for `CellBuilder.base`).** Nearly every maker
  keeps a "made once" dict whose first call also adds the record
  (`builder.made`, `Items.made`, `Npcs.made`, `creatures.made`,
  `Packages.made`, `Sounds.made`, `AmmoMods.made`, `Condition.made`,
  weathers, imagespaces, music, swaps, terminals and about 25 more). A
  replay must restore the memo with the records, or the next live unit
  that asks writes the record twice. Journal.
- **Record order (V).** The plugin writes each group in `add_record` order
  (`record_convert/base/writer.py` `write`), so a replay in another order
  gives a valid plugin with different bytes. Replay must keep first-request
  order, or the writer sorts each group by FormID (a one-time byte change,
  no FormID moves).
- **Counted FormIDs (V).** `CellBuilder.new_id(owner)` without a key gives
  `owner n` by call count (`owned`); 98 ids in the whole map
  (`FormIDs from a counted key`). Owners that repeat: INFO parts, greeting
  INFO/DIAL, `SPEL <owner>`, swaps, the stand-in door, radio program
  steps, emittance weathers. Whoever asks first takes n = 0, so a replay
  changes them unless the counter journals per unit. Better: key them on
  authored data and retire the counter (ledger-pinned, 0 FormIDs moved).
  `keyed` (duplicate check), `top` (max object id) and the writer's
  `_derived`/`_derived_taken` and ledger moves journal too.
- **Accumulators read at the end:** `scripts.used` (the compile and its
  stale-script removal), `scripts.named` (every later script fill),
  `scripts.talks`, `Equipment.by_anim`, `creature_guns` and `weapon_ammo`
  (read by creature units), gun-clip `added` entries (the subgraph race),
  `AmmoMods.loaded`, `Condition.weapons`/`armors`, `Consumables.pending`
  and `fired_by`, `poisons.coats` (unsorted), `Sounds.jobs`,
  `say.voiced`/`silent` (voice jobs, and the stale voice set-aside),
  `Idles.used`, `Packages.greets`/`topics`/`pending`/`scripted`,
  `Perks.pending`, `Radio.made`, `Poses.placed`, `Readiness.entries`,
  `builder.meshes` and `weapons` (Elric and weapon dressing), `npc_ids`,
  `actor_ids`, `held`. Journal.
- **First-wins snapshots.** `Readables.form_map` and `Items._built` copy
  `scripts.named`, `actor_refs`, globals and factions when first called; a
  package's plan comes from the first NPC that runs it; the first spelling
  of a scene keys it; `Idles.used.setdefault`; `Packages.topics.update`
  (last wins). Results depend on unit order: journal, and replay in order.
- **Files outside the builder (V for the last two).** `elric_cache._HELD`
  (pre-Elric bytes for `finish`), `ba2_pack._RUNS` staged textures (a
  texture not re-staged this run is deleted from the archive), and
  `stale_files.made` (files older than the build start are pruned). A
  replayed unit must re-stage its textures and touch its files, or both
  steps remove them. Journal.
- **After assembly already, or should be:** `CombatPerk.write` patches
  every NPC_, `clear_dangling`, `drop_unchanged`, challenges and standings
  (they read `creatures.made`, `npc_ids`, `items.made`), the anim lists
  (could be rebuilt from WEAP records).
- **One count decides behavior:** `build_finish._write_plugin` runs the
  Creation Kit's animation data only if `counts['own-rig creature races']`;
  a build replaying every own-rig creature would skip it. Read the written
  RACE records instead. Every other count is report only.
- **Always run:** `bases`, `parts`, `actor_refs` reservations, places and
  regions, `ref_ids`/`cell_ids`/`door_links`, `forms`, per-world
  imagespace; the setup singletons from `_object_makers` and `_cell_quests`.
- **Harmless:** the `functools.cache` readers in spike and pipeline are
  functions of file bytes; no module cache holds maker output. Per-asset
  caches in Equipment (poses, fits, worn paths) write files on first use
  (inferred).
- **What a recorder hooks:** `export_index.export_records`, `own_records`,
  `export_file`, `Layered`; `install.source_walk`, `plugin_walk`,
  `source_esm`; `plugin_reader.walk` over `builder.fo4`; FO4 `Archives`
  reads; `mesh_cache`/`work_cache` lookups; built-plugin reads
  (`built_plugins`, `master_ledgers`, `held_by`).

**What this changes in the plan.** Three changes before phase 6's recorder
(built 2026-10-31):
1. *The 98 counted FormIDs* were all one record: the TXST each worldspace
   made again for a land texture another had made (`TXST <LTEX> 1`), as
   `Exterior._ltex` kept its memo per worldspace. The whole map wrote 174
   LTEX records for 76 FormIDs, 98 of them duplicates. The memo is the
   build's now (`CellBuilder.land_textures`): one LTEX and TXST per FNV
   LTEX, no counted key left, and 98 duplicate LTEX and their TXST gone.
2. *The own-rig animation step* runs when a written RACE names in a
   subgraph entry a graph in the data folder (`anim_info.needed`), not on a
   count: the game plugin yes (15 races), GRA no. Since 2026-11-11 the step
   is ours and runs on every build (`build_finish._anim_text`).
3. *Record order.* `LedgerWriter.write` puts each top group of plain records
   in FormID order (stable); a group holding GRUPs (cells, worlds, topics)
   keeps its own, as its children follow their parents. A one-time byte
   change, no FormID moved.

The rest is the journal as designed, with the memo-plus-record pairing as
its core rule.

### <a id="journal-state"></a>Journaling shared state generically (phase 6, 2026-11-14)

**Why not a journal per memo.** A probe (`temp/journal_probe/probe.py`,
spike block) walked the builder before and after each base unit and
listed the state paths that changed. Of 28 base units, the routine ones
(STAT, ACTI, MSTT) changed `made`, `counts`, the writer's records and
ledger (`_top_groups`, `_derived`, `_derived_taken`, `ledger.sites`),
`meshes`, `scripts.used` and `sounds`. The first gun changed about 70
paths across `equipment`, `guns`, `clips`, `condition`, `ammo_mods`,
`consumables`, `projectiles`, `perks` and `scripts`. Some of those are lazy
read caches (archive indexes, clip rigs) built by whichever unit asks first;
others are real output (`clips.added`, `condition.weapons`, `by_anim`). The
[shared-state survey](#shared-state) lists about 25 memos and 30
accumulators. Writing a journal entry for each by hand would leave the next
new one unjournaled, with nothing to say so.

**The mechanism (`pipeline/journal_state.py`).** After setup, the builder
is *adopted*:
- every dict, list, set, Counter and defaultdict it reaches becomes a
  tracked copy (`TDict`, `TList`, `TSet`, `TCounter`, `TDefaultDict`);
- every object of our packages gets a tracked subclass (a `__class__`
  swap, so `isinstance` holds);
- a tuple is rebuilt of adopted items.

Each adopted object is named by its path from the root, for example
`builder.equipment.guns.receivers` or `builder.made[74565]`. Two references
to one object share one copy and one name. Names are paths of authored keys
(FormIDs, editor IDs), so the same object has the same name in the next
build.

While a unit runs (`recording`), every change to an adopted object is logged
to that unit as a primitive op: dict set or delete, set add or discard, a
list method, an attribute set. The values are pickled when the change is
made. Objects made in that change are pickled whole; objects adopted earlier
are pickled as their names. `apply` makes the same changes on whatever the
names hold in this build, and raises `Untracked` when a name holds nothing.

Three things are left plain:
- **source records** (a dict starting with `Signature` and `FormID`), as
  read-only input;
- **objects of `INPUTS`** (readers, archive indexes), not walked;
- **values that can't be pickled.** A change storing one logs `UNJOURNALED`,
  and so does a change from another thread. Either one makes the unit
  always-run, counted so the gap shows.

Adopted state pickles plain, so pool workers get ordinary containers and
classes.

**What is not covered by construction:** a plain container a unit keeps a
local alias to after storing it (the store keeps a tracked copy), and
in-place changes to a non-container value (a numpy array). The check for
both is the phase's own bar: an incremental build equals a clean one, byte
for byte.

<a id="journal-units"></a>**Units (`pipeline/journal.py`).** `@unit(site,
done)` turns a maker method into a unit. `done(owner, key)` says whether
its memo already holds the key; a memo hit is a plain call and no unit.
Otherwise, with a store:
- the call is logged to the running unit as an ask;
- then it replays from a valid journal, or runs live and keeps a new one.

A journal holds the unit's ops, with each ask in its place, and its pickled
result. A replay makes the ops again and asks each unit again where the
live run asked it, replayed or live in turn. So memos, record order and
counts come out as a live build leaves them (`tests/test_fo4_journal.py`).

**When a journal replays (`stale`).** Reads of adopted containers are
logged too: a key's value, whether a key or value is held, a length, or
the whole contents, each kept as a digest. The digest is taken over a
fingerprint where:
- an adopted object stands as its name;
- a source record stands as its FormID (the export's identity covers its
  fields);
- other values are pickled.

Before a replay, every read must find the same thing in this build's state
now. Reads are not checked for slots the unit wrote itself, for objects it
made, or for slots written by units it asked. Those asked units must pass
the same check, unless they are already done. So a unit whose read input
changed runs live, and so does every unit that asks it before it is done;
the rest replay. A journal with an `UNJOURNALED` op never replays, and
neither does one whose code changed: each live run keeps the identity of
every repo function that ran in it (`ran_code.capture`, the units it asked
included), and `code_identity.changed` must find none moved.

**Counter increments.** A `Counter` logs the amount each change adds, not
the new total, and its reads are not logged (counts report and decide
nothing). A replay after a unit that ran live and counted differently then
still adds up.

**Running totals and high-water marks** (`MERGES`). Units also keep a few
scalar attributes up to date:
- *totals*, logged as the amount added: the writer's `_record_count`,
  `_derive_collisions` and `left_to_masters`;
- *high-water marks*, logged as the value to keep the larger of: the
  writer's `_derive_max_probe` and the builder's `top`, which `fnv_id` sets
  on every call.

A mark that did not change logs nothing. Any other attribute logs the value
it was set to.

**On the real builder** (spike block, 2026-11-14, `temp/journal_probe`):
- *Adoption:* the builder adopted after setup (572 objects, 0.4 s), every
  base unit recorded.
- *The plugin* came out byte-identical to a plain build (26,300,208
  bytes).
- *The units:* 3,152 base units, none unjournaled.
- *What they logged:* 72,702 changes and 768,680 reads.
- *Where the changes went:* mostly records, the writer's FormID tables,
  `made`, `items.made`, `counts`, `meshes` and gun clip entries.
- *Where the reads went:* mostly `guns.mods` (430,000, a third of them whole
  contents), so a container's whole-contents digest is now kept until it
  changes.

These measurements predate the merge rules: they counted 9,439 writer and
7,700 builder attribute writes, which the merge rules now cover.

**Still to build** for phase 6:
- the store on disk, and `CellBuilder.base` as the first site;
- the rest of the unit key: the export's identity, and files read;
- plain attributes: their writes are logged, their reads are not, so a
  unit reading a scalar attribute another unit set (`self.top = max(...)`)
  is not checked; to be measured on the real builder;
- file outputs (meshes, staged textures, `stale_files`) re-registered on
  replay;
- the Rig Test check.

A build remakes only the records whose inputs or code changed and writes
the plugin from the rest as cached, byte for byte as a clean build would.
Hashed FormIDs already make a record independent of build order, which is
what makes this possible.

**Units.** The build is cut into units, each the records one authored
thing makes: a placed cell (CELL, its references, land, navmesh), a base
form (an NPC, a weapon, a container), a topic (DIAL, its INFOs, its
scenes), a quest (QUST, its aliases, fragments). These are the makers the
build already has (`cell._ref_ids`, `_people`, `_world_groups`,
`_quests`), run per key.

**A unit's journal.** A unit runs inside a recorder that keeps:

- the records it wrote (signature, FormID, bytes);
- the other units it asked for, with the FormIDs they returned (a cell
  asks for its references' bases);
- the export records it read, by FormID and content hash, and the
  Fallout4.esm records it read;
- counter increments, readiness entries, ledger entries and script names
  it added to shared lists.

**Its key** is the hash of: the unit's site and authored key, the code tag
of the modules it ran (`code_tag` as the work cache uses, per module), the
hashes of the export records it read, and the dependencies' FormIDs. The
read set is recorded, not declared: the export index and the Fallout4.esm
reader log each read to the running unit.

**A build** walks the units as now; a unit whose key is in the cache
replays its journal (writes its records, re-registers its requests, adds
its counts) instead of running. Requests replay too, so a cell that
replays still makes sure its references' bases exist.

**Passes that touch every record** (the combat perk added to every NPC,
dangling script properties cleared, room and portal fixes) run after
assembly on the written set, so a unit's output never depends on them;
each must be a cheap transform.

**Correctness first.** The check is the rule: an incremental build and a
clean build of the same tree write byte-identical plugins and ledgers.
A test runs both on the Rig Test region after every change to the build;
the whole map is compared before turning it on by default. A unit that
cannot be journaled (it reads a global the recorder doesn't see) is marked
always-run and counted, so the gap is visible.

**Order of units to cache**, by time: placed references' bases and items
(476 s, then 500 s inclusive in `items`), the world (288 s), people
(291 s), quests (183 s), then dialogue. *Revised 2026-10-31 from the stage
timer:* 440 s of the bases was gun clips (item WEAP), now in their own
cache, and the other base makers come to about 2 minutes (STAT 74 s, ARMO
28 s, the rest under 7 s each). So bases go last; people (229 s), worlds
(183 s), quests (165 s) and the voice step (167 s, outside the units)
come first. Re-rank on the first build with both caches warm. Finishing (680 s: script compile,
archives, plugin write) already caches its parts or is the write itself;
measure it again once the units cache.

**Expected:** a fix in one maker (dialogue options, a creature edit)
rebuilds that maker's units and replays the rest. A rules change, units
untouched, replays everything.

## <a id="which-builds"></a>Part E: which plugins need a build, and code keys by what ran (built 2026-11-03)

Part D makes a build faster once it runs. Two things decide whether a build
should run at all, and both are guessed today.

**Measured, 2026-11-03.**
- *Base game:* of the last 13 whole-map builds (1101 to 1102m), 10 took
  18–38 min. Three took 105–119 min (1102c, 1102k, 1102m), all from caches
  thrown away: `people` 4,239–4,365 s against 196–317 s (face fits), and
  `item WEAP` 455–623 s against 43–81 s (gun clips).
- *Why the caches were thrown away:* every cache's `code_tag` hashes its
  whole import tree, and `fo4_import/nif/blocks.py` is in 12 of the 13
  trees (face fits: 36 files, gun clips 78, rig assets 79). One edit to the
  NIF block writer before 1102m (the screen glare fix) refit every face.
  This is [the audit's](fo4_tool_audit.md#rebuild) "cache keys too broad"
  finding, still open after the gun-clip and LOD cuts.
- *DLCs:* a base-game fix (the Ringo force greet) was followed by
  rebuilding all nine DLCs and packs. None of them writes the records the
  fix changed: `FNV_TES4ScriptPackages` and the greeting line are
  FalloutNV.esm's alone (a DLC's copy derives the master's FormID and
  `drop_unchanged` drops it). Seven of the nine rebuilds, about 50 min,
  changed nothing. Nothing records what a DLC build read from its master,
  so whoever starts the builds has to guess, and guesses wide.
- *At scale:* the app builds a plugin per mod. With 100 mods, guessing wide
  means a change to mod 52 rebuilds everything that loads after it.

**1. A build records what it depended on.** Beside the stamp,
`<plugin>.inputs.json` lists everything the build's output is a function of:
- *Files it opened*, from a `sys.addaudithook` `open` hook in the build
  process and each pool worker: the export files, Fallout4.esm, the
  replacement table, mod sources, static `.psc`, headers, native `.pyd`.
  Size, time and SHA-1 each.
- *Programs it ran*, from the hook's `subprocess.Popen` event: Caprica,
  Archive2, Elric, the Creation Kit, LODGen. Their exe hashes.
- *Its masters' builds, narrowed to what it asked.* A built master plugin
  is opened whole, so its file hash would change on every base fix. The
  reads Part D lists go through `held_by`, `master_records`,
  `master_ledgers` and the master's Scripts folder. Those log the FormIDs
  asked about and the answer each got (held or not, the record body's
  hash, the ledger id), and the master headers compiled against.
- *Code that ran,* by function (below).

**2. Code keys by what ran, not what was imported.** Python 3.12's
`sys.monitoring` (PEP 669) raises `PY_START` the first time each code object
runs. Return `DISABLE` and that function is never reported again, so the
cost is one event per function per process. The build keeps
`{module:qualname: SHA-1 of the function's source}` for every function that
ran. Module and class bodies run at import, so a changed constant counts.
The same record replaces `code_tag` for the work caches: a face fit's key
holds the functions that ran during a fit, recorded on the first fit and
checked on the next. An edit to an unrelated block writer in `blocks.py`
then leaves every face fit valid. A new function can only start running
when a caller that ran changes, or when data changes, so the record cannot
miss one.

**3. A build plan before any build.** `python -m fo4_import.pipeline.plan`
walks the plugins in master order. For each it re-hashes the recorded
functions and files, and re-asks the recorded master questions of the
masters' current builds. Then it prints *build* (with the first changed
input) or *current*. After a base-game fix that touches no DLC record,
every DLC prints current. After a code fix, only the plugins whose builds
ran the changed function print build. For an end user, the app's code is
fixed per release, so a change to mod 52 builds mod 52, then only those
later mods whose recorded questions get a different answer.

**Correctness, as in Part D.** Determinism makes a check possible: a plugin
the plan calls current, rebuilt clean, must come out byte for byte the
same. A test does that on the Rig Test region and one pack, and a
`--verify` option rebuilds one random current plugin per run and diffs it.
A difference means an input the record missed, which is a bug. Until the
check has passed on every plugin, the plan reports and the main session
decides.

### <a id="code-identity"></a>Code identity and what ran (built 2026-11-03)

- **`pipeline/code_identity.py`.** A function's identity is a SHA-1 of its
  syntax tree, leaving out positions, docstrings and the bodies of functions
  defined inside it, which run as code objects of their own. It also hashes
  the module-level definitions the function names:
  - every statement binding or changing that name (`X = ...`, `X += ...`,
    `X.update(...)`);
  - a class's body, with its methods' bodies left out;
  - a decorated function, since a `functools.cache` may answer without
    running it.

  Names are followed through imports, up to 4 definitions deep. The calls in
  an assignment's value count too, since `TABLE = make()` runs `make` at
  import. A key is `<repo path>::<qualname>`. A file edited after the process
  started gives no identity, because the code running is not the code on
  disk.
- **Tested:** a docstring, an unread constant or another function in the same
  module leave the identity alone. The function's body, a constant it reads,
  a class's fields, an import-time call it reads, or a constant imported from
  another module change it.
- **`pipeline/ran_code.py`.** It uses `sys.monitoring` tool 4 and `PY_START`,
  returning `DISABLE` from each report, so it costs one event per function
  per process. `capture()` re-arms the reports with `restart_events()` and
  collects the keys that start inside it. Lambdas, comprehensions and module
  bodies are left out: the function around them ran, and the definitions they
  name are in its identity.

### <a id="build-plan"></a>The inputs record and the plan (built 2026-11-03)

- **`pipeline/build_inputs.py`.** A recorded build calls `start(folder)`; each
  worker process resumes from the `F3NV_BUILD_INPUTS` variable and writes
  `<pid>.json` at exit. A `sys.addaudithook` hook notes `open` (read or
  written, by mode or flags), `os.listdir`, `os.scandir` and
  `subprocess.Popen`. `write()` merges the processes' records into
  `<plugin>.inputs.json`. Left out of it:
  - files the build wrote;
  - the build's data folder, the record folder, `output/fo4_cache` and
    Python's own folders;
  - `.py` files, which are covered by code identity;
  - folders the build wrote below.

  Files are kept by size and mtime, plus a SHA-1 up to 64 MB, so a master's
  script rewritten with the same text is no change. The record also keeps
  the native `.pyd` files loaded, Python's and third-party packages'
  versions, and the command.
- **`MasterLog`.** It keeps the questions the build asked its masters and
  the answers it got:
  - held FormIDs, through `Held`, the frozenset `held_by` returns;
  - ledger answers;
  - record bodies by SHA-1;
  - each master plugin's masters;
  - textures a master packed;
  - master scripts compiled against (`master_scripts`: the `.psc` files the
    compiled scripts name, followed through the ones those name);
  - what it asked the masters' data folders ([master files](#master-files)).

  The plugin, ledger and manifest files behind those answers are left out of
  the file record, so a base rebuild that answers every question the same
  way leaves a DLC current.
- **Questions about mods** (`asked`). The app settings, MO2's ini and the
  profile's mod list are answered the same way: each plugin looked up and
  the file found, each Creation Kit file and the mod holding it
  ([MO2 answers](fo4_mod_builds.md#mo2-answers)).
- **`pipeline/build_plan.py`.** It orders plugins by the masters their records
  read. For each it checks the finished stamp, then code, environment, files,
  folders, programs, then the master questions, asked again of the masters'
  current builds. It prints `current`, `build (first change)` or
  `after <master>`. `--run` builds the first plugin needing it, then checks
  again, until none needs a build. `--verify` rebuilds one current plugin and
  compares its plugin and ledger bytes.
- <a id="plan-dependents"></a>**A master brings its built dependents.** A
  DLC's override of a master record wins in game, so a change to how the
  master converts that record needs the DLC rebuilt too, or its older
  override hides the change (the radio fixes changed Fallout3.esm's
  `RadioGalaxyNewsQuest`, Broken Steel overrides it, and only Fallout3.esm
  was rebuilt). The plan and `--run` therefore add every built plugin in the
  folders beside those named whose last build read one as a master,
  directly or through another (`with_dependents`); `--only` plans the named
  ones alone (the chain passes it, as it leaves The Frontier out on purpose).
  A master that is not planned is read from the folder the last build read it
  in, whatever profile Mod Organizer has selected
  ([#472](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/472)).
  Which dependent is rebuilt is decided per record: a dependent's build logs
  the SHA-1 of every master record it wrote (its overrides, and the master
  records it reached and dropped as unchanged), and after the master's
  rebuild the plan reads them again, so only a DLC whose records changed
  builds (`master record 02022486: Fallout3.esm changed its QUST, which
  this overrides or read`). Before the master is rebuilt the plan cannot
  know which records will change, so each dependent shows `after`.
  Measured on the MO2 mods folder: Fallout3.esm brings its 5 DLC,
  FalloutNV.esm its 9.
- <a id="wrong-path"></a>**A path that names nothing built is refused
  ([#270](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/270)).** Looking
  for a plugin's records moves those an older build left beside it into the
  records folder (`build_files.moved_in`). Given a path inside that folder
  (`F3NV_Build.mohidden/X.esm`), it took the current records for old ones and
  moved them a folder deeper, and the next question found no build. The plan
  and the script hotfix now stop on a path with no plugin (the plan: and no
  build stamp) before they look. `moved_in` itself is unchanged: every build
  ran it, so an edit there would make every built plugin stale.
- <a id="new-mods"></a>**New mods in a round (`--new`, issue #348, 2026-12-27,
  no real round yet).** A mod that has only an export joins with

  ```
  py -3.14 -m fo4_import.pipeline.build_plan --run <built plugins...> --new "<mod>" "<mod>" ...
  ```

  - *Naming.* `<mod>` is the mod's folder in the export folder
    (`"NVBI Version 1 dot 55"`), its plugin (`NewVegasBounties.esp`), or the
    path of that folder. A mod folder with several plugins gives all of them.
    A name with no export stops the command. Without `--run` the mods are
    listed (`new (first build, into <folder>, after <masters>)`).
  - *The command.* `app/new_mods.py` asks `stages.command` for the build stage
    of that add-on with the whole scope, so it is what Convert runs: output
    folder (`F3NV FNV - <plugin>`), masters' folders, scripts, mod sources,
    replacements, light choice and scope. The settings are the saved ones, with
    the game's own output folder and the export folder, scripts folder and
    settings file its last build names. `--export-root` and `--scripts-root`
    move them as they do a rebuild's. All of it is made before anything runs,
    in a process of its own (`first_build.first_builds`): a mod's scope reads its
    masters' exports.
  - *Order.* A new mod builds after its masters, new, stale or current, and
    their faces; its own faces stage follows it. Its built masters are planned
    even when not named, so `--new` alone also works; what else reads those
    masters comes too, unless `--only`.
  - *Memory.* It counts by its export
    ([first build](fo4_build_resources.md#first-build-memory)).
  - *Failure.* A mod that cannot be built (a master neither converted nor in
    the round, no export of it or of a master) is `left out` with the reason
    and gives exit code 7 at the end. It, and one whose build fails, leaves out
    only the plugins reading it.
  - *The same command again.* A mod with a finished build is planned as any
    built plugin; one whose build stopped is built with the app's arguments.
- **A rebuild writes the plugin where it is (fixed 2026-11-13).** `--run`
  replays the last build's arguments, from the inputs record or else the
  stamp. Nine plugins had been built in `temp/profile_data_<x>` and then
  deployed, so their stamps named the scratch folder. A replay wrote the
  scratch copy again, the MO2 plugin never got a record, and Caravan Pack
  built over and over from 04:30 to 06:20. Now:
  - `retarget` points `--out` and `--data` at the plugin's own folder;
  - `--plugin-dirs` names the folders of the plugin's masters among those
    planned, then of the others where the last build read them (the scratch commands named a stale `temp/profile_data` base);
  - the stamp keeps `argv` as a list, and an old stamp's space-joined
    command is split back with mod-folder spaces kept (`stamp_argv`);
  - a plugin still needing a build after its own build stops the run
    (exit 3).
- <a id="master-scripts"></a>**A dependent reads its master's scripts where
  the master's build wrote them (fixed 2026-12-08).** A DLC compiles against
  and layers over its masters' converted `.psc`, which were looked up beside
  its own scripts folder, named for the master. FalloutNV.esm was built with
  `--scripts temp/fo4_scripts/FalloutNV.esm` and its DLCs with
  `D:\F3NV Work\scripts\<DLC>`, so Dead Money compiled against an older
  FalloutNV `TES4Polyfill.psc` in `D:\F3NV Work\scripts\FalloutNV.esm`
  (`ShowBarterMenu` with one argument: one script failed). Now
  `build_steps.master_scripts_dir` takes the `--scripts` the master's
  build stamp records, else the folder beside, for the compile, the layered
  script reads (`cell._script_dirs`) and the script overrides
  (`script_links.ScriptLinks`). The stamp is left out of the
  dependent's record.
- <a id="owned-lists"></a>**Other plugins' script lists are not inputs
  (fixed 2026-11-13).** Script conversion files each plugin's list of the
  scripts it wrote (`<owner>.owned.txt`, `script_convert/ownership.py`)
  beside its scripts folder, which for FO4 is the shared `temp/fo4_scripts`.
  So every plugin's build read every other plugin's list as if they shared
  one folder (they don't: each has `temp/fo4_scripts/<plugin>`), and Dead
  Money's script build made FalloutNV.esm look changed. `convert_scripts`
  now leaves that folder and the lists in it out of the record.
- **The plan reads masters in the plugin's numbering (fixed 2026-11-13).**
  Each master file numbers FormIDs by its own master list (Dead Money's own
  records are `03`, and so are Honest Hearts'). The build reads masters
  through `built_bytes`, renumbered to the dependent plugin's list; the plan
  read the raw bytes. So Agua Fria (eight masters) asked "does Dead Money
  hold 03000FD0?", the build answered no, and the plan found Honest Hearts'
  own `03000FD0` and rebuilt it until the loop guard stopped the run.
  `_held` and `_records` now read through `read_built`, the same
  renumbering read fresh from disk, as the plan outlives masters' rebuilds.
- **The plan reads the code on disk (fixed 2026-11-06).** Code identity is
  unknown for a file edited after its process started, which protects a
  build whose running code is not on disk. The plan process runs none of the
  code it checks, but it lives through a whole `--run`. A peer session's edit
  20 minutes into a 10-plugin run (`gun_anim_text.py`) left its identity
  unknown for the rest of the run, so Caravan Pack, built from that code,
  was "changed" after each build and rebuilt 8 times (about 7.5 min each).
  Each `plan()` now calls `code_identity.rebase()`: the code on disk is the
  code to compare, its identities computed afresh.
- <a id="plan-guards"></a>**`--run` guards (2026-11-13).** Three ways a run
  went wrong unseen now stop it, each with its own exit code:
  - *Scratch masters (exit 5).* A plugin outside `temp/` whose last build
    read a master inside it, or whose next build would, is refused before
    anything runs (`scratch_masters`). A rebuilt Caravan Pack against a
    `temp/` copy is how the loop of 2026-11-12 started.
  - *One pass, nothing built twice (2026-12-23).* `run` walks the plugins
    once, masters first (`reads`: its last build's masters, or its header's
    when the last build failed and left no record): it judges a plugin,
    builds it when needed, runs its faces when due, and only then judges
    those reading it. A build that leaves its own plugin needing
    another fails it (exit 3). After the walk the plan is made once
    more; a plugin that needs a build again because a later build changed
    what it reads is named (exit 4), not built. Before, every due faces
    stage ran first, also for plugins the run then rebuilt, and the whole
    plan (about 65 s for 24 plugins) was made again after each build.
  - <a id="side-by-side"></a>*Side by side (`Round`, #263).* A plugin is
    judged once every master of it in the run is done, faces included, and
    starts as soon as a [place](fo4_build_resources.md#side-by-side) is free.
    Of those ready, the one with the most recorded seconds behind it (its own
    and its longest line of readers) starts first. A plugin that fails, or
    whose faces do, leaves out only the plugins reading it; the rest are still
    built, and the run ends with the first failure's code.
  - <a id="replay"></a>*Each plugin replayed by its own module.* A stamp's
    command names the module that built it; `--run` rebuilds with that
    module, not always `pipeline.run`. An asset overlay
    (`pipeline.overlay`, e.g. `F3NV - NVTUP and NVMIM.esl`) is retargeted to
    its own folder (`--out`, `--name` its stem) and to the planned masters'
    current paths (`--built`, its header's masters found in the plugins'
    folders). An old space-joined command is split back by flag: one path
    (`--out`), several paths (`--built`, `--mods`, `--plugin-dirs`; each the
    longest run of words naming an existing path) and text (`--name`, every
    word up to the next flag). Before this an overlay's replay failed with
    "required: --export" and stopped the run (2026-11-13). Overlay now
    records its reads like `pipeline.run` (an inputs record, its `--built`
    plugins as masters, `argv` in its stamp), so the plan orders it after
    its masters and rebuilds it only when the files it read (the masters'
    file lists and texture records, the replacer mods' files, the exports)
    or its code changed. An overlay built before then has no record and is
    rebuilt once.
  - *Faces reset by a rebuild.* A rebuilt plugin whose faces stage had run
    on its previous build gets that stage again, with the recorded
    arguments, right after its build (`Round.faces`,
    [faces-stamp](fo4_facegen_plan.md#faces-stamp)). Its failure stops the
    run with the stage's exit code.
  - <a id="moved-app-folder"></a>*A moved app folder (2026-11-23).* A record names the app folder that made it (`root`;
    before that, the folder of the `fo4_import` its `dirs` list).
    `build_plan.here` reads every path inside it (`argv`, `files`, `dirs`,
    `programs`, `natives`) as the same path in the app folder running now,
    and the faces rerun starts in this app folder with its recorded paths
    moved the same way: f3nv-0.3's first upgrade, unzipped over a renamed
    0.2 folder, crashed starting the faces rerun in the deleted
    `D:\fo3fnv-in-fo4-f3nv-0.2` (WinError 267), and would then have
    replayed the build against the export there. The export and caches now
    live outside the app folder ([work folder](fo4_gui.md#work-folder)).
- <a id="one-truth"></a>**The record alone decides (2026-12-23, issue
  240).** The inputs record is the one source of truth for "does this plugin
  need a build", and it knows nothing of releases, tags or dates. Until
  then a plugin whose stamp named an older release was always out of date,
  and `--run` refused it (exit 7): after the tag `f3nv-0.29` all 20 built
  plugins had to be converted by hand, outside the plan. That run built every
  plugin before any faces, so five Fallout 3 DLC, TLD and YUP were built
  twice. What the record holds was also wider than what a build uses. Each
  entry is something that made plugins build for nothing:

  | Recorded before | What changed it | Now |
  |---|---|---|
  | The masters' Main, Textures and Voices BA2s, by size and time | Any rebuild or faces run of the game | The answers they gave ([master files](#master-files)) |
  | All of a master's converted scripts (about 18,400 of FalloutNV.esm's), whenever a memo had to read them | Any script fix in the game | The scripts compiled against (40 to 770), and a digest of what the rest say (`say_topics.SAID`) |
  | Every repo folder Python's import system listed (`tools`, `core`, `fo4_import/spike`...) | A new `.py` file anywhere in them | Left out: code identity covers code |
  | The user's Python packages folder | Installing any package | Left out: the versions loaded are recorded |
  | The `git` that named the build's release and commit, until 2026-12-27 (#375) | Starting the build from another window: Git Bash finds `mingw64/bin/git.exe`, PowerShell `cmd/git.exe`, so both games were stale | Left out, also of older records: `build_inputs.UNDECIDING` lists the programs whose output reaches no converted record (`git`, `taskkill`). The others recorded in 28 builds are Python, Caprica and ffmpeg, which do |
  | The listing of every folder in the masters' data folders, their `.record` folders (one file per process, named by its id) included, until 2026-12-24 | Any rebuild of the game | Left out like their files. The first round that rebuilt FalloutNV.esm alone queued its nine DLC and packs and eight mods; stopped after one |

  - `aside(folders)` leaves a bulk scan's reads out of the record; a file read
    for itself at another time is still an input.
  - **What still refuses (exit 7, `unrepeatable`)** is a last build that
    really cannot be run again: nothing recorded its command, the build no
    longer takes one of its options (`build_args.refused`), or the export,
    settings or replacement file it names is gone. Every plugin is checked
    before anything runs, and by the chain before the base builds.
- <a id="master-files"></a>**Master files: answers, not archives
  (2026-12-23).** `master_files.register` leaves the masters' data folders
  out of the file record; the log keeps:
  - `copies`: for each file `drop_loose` compared, its size, its SHA-1 when a
    master's had that size, and whether it was left out (null: no master had
    one there);
  - `files`: the SHA-1 of each file read through `data_reader` (animation
    data), or null;
  - `meshes`: the finished-mesh marks asked for;
  - `compiled`: which scripts the masters ship compiled;
  - `prints`: a fingerprint of each folder (path, size and time of every
    file but plugins and build records). While it stays the same, `copies`
    and `files` are not asked again.

  Measured on the built FalloutNV.esm folder (96,474 archived meshes and
  materials): the index 0.14 s, 20,000 answers (890 MB) 5.7 s. They are kept
  for every add-on checked in the same run. A record from before this has none
  of these and still lists the archives, until its next build.
- <a id="masters-faces"></a>**A build waits for its masters' faces
  (2026-12-23).** The faces stage changes a master's `NPC_` records, which a
  dependent build overrides, so an add-on built between a master's build and
  its faces needs building again. `pipeline.run` therefore does not start
  (exit 8, before the lock and the stamp) while a plugin in `--plugin-dirs`
  has faces from an earlier build of it, and prints the command that runs
  them. The app says the same of an add-on's Build stage, and adds the faces
  stage to a whole build of a plugin that had faces. Faces that never ran
  hold nothing up: they are optional.
- <a id="plan-memos"></a>**A plan reads each thing once (2026-11-14).** With
  33 plugins a `plan()` took 23–55 s, and `--run` makes one after every
  build: about 30 min of a full chain. Profiled:
  - each plugin's inputs record (several MB of JSON) was parsed 230 times,
    because `ordered()` re-read it for every comparison (11 s);
  - every recorded input file (about 25,000 per plugin) was hashed even
    when its size and mtime matched (0.9 s a plugin);
  - each plugin's master check walked all of FalloutNV.esm's 494,374
    records twice (FormIDs held, then bodies read) and reloaded its ledger
    (2.7 s a plugin).

  Now, within one `plan()` (all cleared at its start, so each plan still
  sees the disk as it is): the record is read once per file mtime; a file is
  `stat`ed once and hashed only when its mtime moved; a master is walked
  once per (masters numbering, signatures read) in `built_walk`, its FormID
  set built once (`held`), and each ledger read once (`read_ledger`).
  Measured on the 33 plugins: 23 s → 5 s (stopping at code), 55 s → 18 s
  (through the master checks; 7 master walks of about 1.4 s remain, one per
  numbering and signature set).
- <a id="lean-plan"></a>**A plan keeps nothing once it has answered
  (2026-12-24, #263).** Those memos were cleared only at the *start* of a
  plan, and the parsed records never, so a process that had planned 26
  plugins sat on them while the builds ran beside it: the chain held 5.1 GB
  and `build_plan --run` 2.9 GB. A round started another build only with that
  much room, so none ever ran side by side on a 32 GB PC. One plugin's record
  (25 to 43 MB of JSON) is about 90 MB in memory and is read in 0.1 s; one
  walk of a master is about 60 MB. Now:
  - `plan()` and `check()` clear every memo when they end, failed or not;
  - only the last record is kept (`_inputs`); which masters a plugin reads
    (`_masters_kept`), all that `ordered()` compares, is kept by itself;
  - at most 12 walks are kept during a plan, with one object per signature.

  Five New Vegas plugins, old and new side by side: the same verdicts in the
  same 26 s, 1,408 MB left before and 311 MB now. The chain also plans once
  where it planned twice (its `plan` step, then the `others` estimate).
- <a id="between-builds"></a>**Time between builds (2026-11-14).** The
  2026-11-14 chain's `--run` took 14,994 s for 31 plugins, of which 8,689 s
  fell inside the builds' `built in` lines: about 200 s a plugin outside
  every stage. Measured offline: the plan 55 s (18 s after
  [plan-memos](#plan-memos)), the inputs record 13 s (5.7 s stamping
  34,769 read files, 7.1 s hashing 3,632 code keys, TLD_Travelers), the
  faces check 0 s, imports 1.7 s, and the stash restore and drop about 4 s
  and 7 s ([loose-stash](fo4_pipeline.md#loose-stash); every plugin's stash
  matched its archive afterwards). About 120 s a plugin is still unnamed,
  so each part now prints its own time (`stage_timer.clocked`):
  - `plan: <n> plugins in <s>s (faces check <s>s)` before each build;
  - `<plugin>: build process <s>s, start to exit` after it;
  - in the build, the restore's seconds and whether the stash came back or
    the archive was written out, `inputs record written in <s>s`, and the
    drop's seconds.

  The process time less `built in` and those three is the start-up (heavy
  lock, imports, the estimate).
- **Tested** (`tests/test_fo4_build_plan.py`):
  - a DLC stays current after the game gains a record and changes one it did
    not read;
  - it needs a build after the game changes the record it read, or drops the
    one it asked about;
  - the plan puts it after a game that needs a build.

**Where the time goes after both** (estimates from the numbers above):
- *A base-game fix:* 18–38 min, not 105–119 min when a shared mesh file
  changed.
- *The DLCs:* those whose recorded reads changed, often none, against about
  60 min for all nine.
- *Part D:* still what takes a needed build from tens of minutes to
  minutes.

### <a id="build-parts"></a>Build parts: records and assets (2026-11-14, in progress)

**Why.** A build is one unit: any changed function it ran rebuilds the whole
plugin, records, scripts and archives. Over the chain log's history the
rebuild triggers were `hknp_mesh.py` 16, `ba2_pack.py` 14, `collision.py`
10 (asset code: 40 of 64), `cell.py` 14, `cleanroom.py` 5 and
`process_job.py` 2. The 2026-11-14 chain spent about 4 h rebuilding all 31
plugins for `hknp_mesh.py::_keys` and `cell.py::_master_places`.

**Parts.** Each stage names its part where it is defined (`timed(name,
part)`); a stage without one is in the part of the stage around it, and the
build starts in `records`. `meshes` is `collision` and `object LOD` (they
finish the meshes the records part wrote); `archives` is `main archive` and
`FaceGen and texture archive`. `mesh cache` and `sounds` stay in records:
the mesh cache only fills the cache, and the record stages copy each mesh
into the build (`builder.base`), so a mesh writer change cannot be replayed
without them.

**What a part ran and read.** `ran_code.enter_part` re-arms the recorder
each time the build moves between parts, so a function is noted in every
part it ran in. A pool worker takes the part of the stage that started it
(`PART_ENV`, inherited when the pool spawns; every pool lives inside one
`with` block in one stage). The inputs record keeps `code_parts` {part:
keys}. Files the records part read that the build itself wrote (meshes the
mesh cache converted, read for attach points and bounds) are kept with
their SHA-1 (`made_reads`): records depend on them.

**The plan.** A changed code key is reported with the parts it ran in
(`code <key> (parts: archives)`; `unknown` for a record from before parts).
A plugin built by `pipeline.run` whose only change is code that ran in
`meshes` or `archives` alone is replayed (`build_plan.replay_parts`,
`rebuild`), not built: `part_replay` restores the loose files, runs the
meshes part when it changed (below), the FaceGen prune and the texture pack
(`faces_and_textures`, without the texture prune: a replay stages no
texture, and the prune would empty the archive) and the Main pack, drops
the loose files, and gives the inputs record the code as it is now. When a
`made_reads` file changed it drops the record and exits `NEEDS_BUILD`, and
`rebuild` builds the plugin whole. The chain runs it on the base first
(`base replay`), so a replayed base is current and **base** is skipped
([steps](fo4_chain.md#steps)).

<a id="meshes-replay"></a>**The meshes part.** Elric (and our writer,
[hknp_write](fo4_hknp_writer.md#seam)) reads each mesh as the records part
wrote it, with its pre-Elric Havok blocks; after a build only the finished
NIF is on disk. The finished NIF is a function of those pre-Elric bytes
alone (the graft keeps our render blocks), so `elric_cache.finish` keeps
each one it takes in `output/fo4_cache/pre_elric`, zlib-compressed and
named by its SHA-1 (`keep_input`), pruned with the other caches. The store
dedupes across plugins and builds: the finished-NIF cache it mirrors held
24,268 entries in 1.57 GB on 2026-11-14 (the 33 plugins' loose `Meshes`
folders: 70 GB, most of them no Havok input). Each build writes a replay
manifest beside the plugin (`replay_manifest`): every path `finish` took
with its pre-Elric SHA-1, the master's finished-alike marks, the weapons,
the object LOD worlds, the finished list and the export. A meshes replay
holds each path's pre-Elric bytes again (`write_mesh`) and runs `finish`,
the weapon dressing and object LOD as the build does, then the copies a
master holds alike are dropped and the finished-mesh record rewritten,
then the archives as above. A pre-Elric file gone from the store makes the
plugin need a whole build.

**Proof** on a scratch copy of the Tribal Pack folder and its texture
staging, code unchanged: 11 s (the whole build: 62–80 s); Main 12,138
entries and Textures 1,752, the same names and sizes before and after.

<a id="scripts-replay"></a>**The scripts part (2026-11-15, not yet run on a deployed plugin).**
`script conversion` (the `script_convert.pipeline` subprocess inherits the part through `PART_ENV`) and
`script compile` are the `scripts` part. Script work is a small share of a build: for YUP, 20 s of conversion,
25 s of compile and 27 s for the Main archive, out of 422 s. Before this, every `script_convert/` change rebuilt
every plugin whole, which came to about 2 hours on 2026-11-15 (a trace line in the quest polls).

The record stages read the converted `.psc` files too: properties for VMADs, stage fragments, `SayWhenFree`
topics, the quests a script starts or writes, and a script's first line. So a replay converts again and first
compares, per script folder (its own, then each built master's), a digest of what those stages read
(`spike/script_view.py:view`, cached by file stamp). If a digest differs, the plugin needs a whole build.
`script_view.READERS` lists the modules that read a converted script's text, and a test fails when another
module starts to, so a new reader has to add what it reads to `view`.
The converted scripts' folder is left out of `made_reads` (the digests stand for it). The compile staging
folder now falls in the scripts part, so it is no longer a records read. Before this, YUP's record held 265
`.psc` files among its 583 `made_reads`.

The replay manifest's `scripts` entry keeps what a replay needs: the export, the folder, the scripts the build
compiled, the built masters, the digests, and the links its changed master scripts look up
([changed scripts](#changed-scripts)), given to the scripts converted again before the digests are compared.

A master's converted scripts that changed (`masters.scripts`, the files a dependent compiled against) used to
make the dependent build whole. Now they add the scripts part instead, and the replay writes the new SHA-1s.
Only `Main` is packed again; textures are packed only with the meshes or archives part.

**Proof** on a scratch copy of the Tribal Pack folder: a scripts replay took 14.8 s (the whole build: 40 s).
Main came out the same (8,082 entries, the same names and sizes), and the plan then called the plugin current.
The first run found a bug that every replay had: the `made_reads` check ran after `drop_packed` had removed the
loose files, so any made file the records read and Main packs looked changed (37 meshes here). The check now
runs before the loose files go.

**Order.** (1) record parts and name them in the plan: built.
(2) replay the archives: built, proven as above. (3) replay `meshes`
(collision, object LOD) from the pre-Elric store and the replay manifest:
built. (4) the mesh writers, which need the record stages' mesh copies
(phase 6, record-level builds). Parts, the store and the manifest are
written from the next build on; until then every plan says
`parts: unknown` and builds whole.

## <a id="phases"></a>Phases

| # | Work | Done when | Size |
|---|---|---|---|
| 1 | The game plugin as `FalloutNV.esm`, flagged master (built 2026-10-30, played in the 2026-11-14 play test): voice and FaceGen folders filed under the old name move once, and the FaceGen meshes' face texture paths (the CK writes the plugin name into them; purple faces when stale, played 2026-10-30) follow (`spike/plugin_rename.py`) | The game plays as before | S |
| 2 | Master-aware FormIDs and ledgers read from masters (built 2026-10-30: `base/source_ids.py`; `LedgerWriter` reuses a master's generated id and leaves its record to the master; each FO4 plugin takes its source plugin's name) | The game rebuilt with 0 FormIDs moved; a unit test of a two-plugin build | M |
| 3 | Layered export and binary source (built 2026-10-30; [part A](#dlc)) | A DLC export resolves every FalloutNV.esm reference | M |
| 4 | Gun Runners' Arsenal (built 2026-10-30, FO4Edit clean, not played; [as built](#dlc-build)), then the courier packs (built 2026-10-31, no play recorded; [as built](#courier-packs)) | Built, FO4Edit clean, played | M |
| 5 | Proxy records and mod patch plugins; the app builds patches | The with-mods table as patches; the game plugin byte-identical with and without them | M-L |
| 5a | [Part E](#which-builds) (built 2026-11-03; `--verify` not yet passed on every plugin): each build's inputs record, code keys by functions that ran, the build plan | After a base-only fix the plan calls every DLC current, and rebuilding one clean matches byte for byte; an edit to an unrelated part of `blocks.py` refits no face | M |
| 6 | Incremental records: the recorder and journal, one unit kind (bases) (groundwork built 2026-11-15, opt-in `F3NV_JOURNAL`, `428cee65`: [units](#journal-units)) | Rig Test incremental = clean, byte for byte | L |
| 7 | Incremental for every unit kind | Whole map incremental = clean; a one-maker fix rebuilds in minutes | M |
| 8 | Honest Hearts, Dead Money, Old World Blues, Lonesome Road (built, not played: ROADMAP "Story DLC") | Each built and played, with its own mechanics | L each |
| 9 | Rules plugin, if 7 leaves rules changes slow | Built; game records name its forms | S-M |

Phases 2 and 3 come before any DLC; 5 and 6 don't depend on the DLC
phases and can run beside them.

## <a id="saves"></a>Save games

A save names records by plugin filename and object id. So:

- The game plugin became `FalloutNV.esm` on 2026-10-30, which breaks every
  earlier save; none mattered. From here its name is fixed.
- A record moved to another plugin (the rules plugin) is a new form to a
  save: the player's perks and ability come back through the new game
  script on load (`GivePerks` already re-adds), the settings need none.
  Measure the records that move, then ask before shipping it.
- DLC and patch plugins only add; the game plugin's records keep their ids.

- The master mark can be added to or taken off a plugin: its file name and
  object ids stay the same ([below](#master-mark)). Not tried on a real save.

## <a id="master-mark"></a>The master mark

FO3/FNV and FO4 sort plugins marked as masters (header flag 0x1) ahead of
the rest, whatever the file's ending. Of the 12 `.esp` mods exported on
2026-12-25, 5 have the mark: Goodies, DLC Enhancements, ExtraGoodies, NVMIM
and NVWillow. A build keeps the
source's mark, and an `.esm` always has it
(`core/plugin_masters.loads_as_master`). Until #297 the file's ending
decided, so Goodies loaded after AguaFria.esm, which edits it.

What the mark changes in FO4, read in Fallout4.exe 1.11.240 (RVAs):

- **Order.** The plugin list puts marked files first and keeps the player's
  order among them (`0x2e9020`); a master's own masters move ahead of it
  (`0x2e78a0`).
- **Placed objects.** An unmarked plugin's temporary references are all read
  at startup (`0x2e9fa0`). A marked plugin's are read when their cell loads
  (`0x4d4830`); one that is already in memory is not read again, so an
  override must be in the header's `ONAM` list to win (`0x2fa560`). The
  writer lists every one, for unmarked plugins too (Goodies.esp: 683).
- **Dialogue** doesn't depend on the mark. A quest that isn't start enabled
  reads its dialogue when it starts (`0x6736b0`), from each plugin in load
  order (`0x672de0`), so the last one wins without an `ONAM` entry. Vanilla's
  DLC list their dialogue overrides; ours don't, and don't need to.
- **Precombined meshes** are read from marked plugins only; mods have none.

## <a id="left-out"></a>Considered and left out

- **Plugins by record type** (creatures, world, dialogue): FO4 plugins
  reference only their masters, and FNV's content references in circles
  (quests alias placed actors whose packages and scripts name quests), so
  the seams would cut references; and each part reads most of the export,
  so it would not build faster.
- **Merging the DLC into one plugin:** every DLC object id would need a
  new range (FNV's DLC reuse low ids), fixed forever once saves exist, and
  users could not leave a DLC out.

## <a id="open"></a>Open questions

- One combined mod patch or one per mod source? One per source lets a
  user drop a mod by dropping its patch; one combined is simpler to load.
- Does a DLC build need more of the game build than FormIDs and the
  ledger give (phase 3 measures it)? (The ledger ships beside the plugin;
  see [FormIDs](#formids).)
