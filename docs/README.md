# docs/ — where documentation goes

> **Most docs outside `fork/` are inherited.** This repo (FO3/FNV → Fallout 4)
> was copied from an Oblivion/Morrowind → Skyrim converter. A row marked
> **Skyrim (inherited)** describes that converter, not the Fallout 4 path;
> **Partly Skyrim (inherited)** marks a doc about code both paths use, and its
> banner says which parts still apply. Unmarked docs describe shared code. They
> stay in place because deleting them would conflict on every merge from
> `standalone`. The Fallout 4 docs are in [fork/](fork/ROADMAP.md).

Sorted by KIND, not by subject: the big files all span several subjects, but an
agent always knows which KIND it just produced.

## Where does my new document go?

1. Not prose (image, icon, data table)? → `assets/`
2. Describes a format or contract that exists independent of our code? → `reference/`
3. Describes work not yet done? → `plans/`, with `Status: PLAN` on line 2
4. A dated count over a corpus? → `audits/`
5. Explains code that EXISTS? → `commentary/`, named `<package>_<subsystem>.md`

**Naming:** `lower_snake_case.md`, named for its SUBJECT only. No ALLCAPS, no
`Title_Case`, no dates, and **no kind suffix** — the folder already states the
kind. `audits/aggression_faction.md`, not `..._audit.md`;
`commentary/asset_convert_nif.md`, not `..._notes.md`;
`reference/pipeline.md`, not `..._reference.md`.

**One kind per file.** A dated fix narrative inside a reference doc, or a
"verified correct, do NOT fix" finding inside an audit, belongs in `notes/`.
Split it out rather than appending to whichever file looked closest.

`python tools/validate/doc_links.py --index` checks that every link resolves
and that every doc below appears in this table.

## `reference/`

What a format or contract IS. Stable; no dates, no status.

| Doc | Covers |
|---|---|
| [address_library_formats.md](reference/address_library_formats.md) | **Skyrim (inherited).** Address Library database formats 1/2/5, and why VR resolves by signature |
| [creature_bug_reports.md](reference/creature_bug_reports.md) | **Skyrim (inherited).** User-filed creature bug reports, verbatim |
| [creature_race_equivalence.md](reference/creature_race_equivalence.md) | **Skyrim (inherited).** Skyrim ↔ Oblivion Creature Equivalence Map |
| [dialogue_engine_contracts.md](reference/dialogue_engine_contracts.md) | **Skyrim (inherited).** Dialogue contracts read out of SkyrimSE.exe |
| [fallout_ai_packages.md](reference/fallout_ai_packages.md) | AI packages in FO3/FNV against Fallout 4: when a package is picked, which one, the flags, start and end, interrupts, the fallback; what our converter does |
| [fallout_crime_and_aggression.md](reference/fallout_crime_and_aggression.md) | Crime, alarms and aggression in FO3/FNV against Fallout 4: who commits and witnesses, karma, reputation and hostility, friendly fire, who attacks on sight, aggro radii; what our converter does |
| [fallout_detection.md](reference/fallout_detection.md) | Sneak and detection in FO3/FNV against Fallout 4: the loop, the score, what detection starts and what reads it; what our converter does |
| [fallout_dialogue_start.md](reference/fallout_dialogue_start.md) | How dialogue starts in FO3/FNV against Fallout 4: passing greetings, force greets, the player talking, NPC chats, idle chatter, combat barks, Say/SayTo; what our converter does |
| [fallout_followers.md](reference/fallout_followers.md) | Followers and companions in FO3/FNV against Fallout 4: what a teammate is, how a follower follows, the companion wheel and command mode, combat; what our converter does |
| [fallout_melee_combat.md](reference/fallout_melee_combat.md) | Melee combat in FO3/FNV against Fallout 4: when an NPC swings, which attack, reach and hit, what interrupts it; what our converter does |
| [fallout_ranged_combat.md](reference/fallout_ranged_combat.md) | NPC ranged combat in FO3/FNV against Fallout 4: when an NPC fires, bursts and pace, spread, strafe and cover, weapon and grenade choice; what our converter does |
| [fallout_injury.md](reference/fallout_injury.md) | Injury in FO3/FNV against Fallout 4: body parts, limb damage and crippling, knockdown, dismember and explode on death, essential and bleedout, criticals; what our converter does |
| [fallout_vats.md](reference/fallout_vats.md) | V.A.T.S. in FO3/FNV against Fallout 4: AP cost, pool and regen, hit chance, time and damage while shots play, criticals and the crit meter; what our converter does |
| [fallout_leveling.md](reference/fallout_leveling.md) | Experience and leveling in FO3/FNV against Fallout 4: XP curve and cap, XP sources, skill points, perks and Health per level, the level-up menu, NPC level scaling; what our converter does |
| [fallout_sleep_wait_travel.md](reference/fallout_sleep_wait_travel.md) | Sleep, wait, fast travel and game time in FO3/FNV against Fallout 4: TimeScale, where each is allowed, healing, Well Rested, travel time, respawn and restock; what our converter does |
| [fallout_barter.md](reference/fallout_barter.md) | Trading in FO3/FNV against Fallout 4: buy and sell price formulas, Barter skill vs Charisma, scripted discounts, vendor caps and what vendors trade; what our converter does |
| [fallout_lock_hack_pickpocket.md](reference/fallout_lock_hack_pickpocket.md) | Lockpicking, terminal hacking and pickpocketing in FO3/FNV against Fallout 4: skill gates, sweet spot and pins, force lock, words and lockout, pickpocket chance, XP; what our converter does |
| [fallout_explosives.md](reference/fallout_explosives.md) | Explosions, mines and grenades in FO3/FNV against Fallout 4: damage falloff, armor and line of sight, mine triggers, delay, owners and disarming, fuses, scripted traps; what our converter does |
| [fallout_chems_radiation.md](reference/fallout_chems_radiation.md) | Chems, addiction, healing and radiation in FO3/FNV against Fallout 4: addiction odds by dose, withdrawal, stimpaks and limbs, radiation sickness vs max Health; what our converter does |
| [fallout_damage.md](reference/fallout_damage.md) | Hit damage in FO3/FNV against Fallout 4: skill and Strength terms, sneak and difficulty, DR then DT then ammo and perks in order, blocking DT, FO4's resistance curve; what our converter does |
| [fallout_karma_reputation.md](reference/fallout_karma_reputation.md) | Karma and FNV reputation: the engine's clamps, labels, titles, messages, reputation ranks and commands, checked against our standings scripts |
| [fallout_dialogue_checks.md](reference/fallout_dialogue_checks.md) | FO3's Speech challenge roll, the engine's `[Speech 50]` tag from INFO KNAM, challenge XP and Speech stats, checked against our FO4 dialogue |
| [fallout_npc_inventory.md](reference/fallout_npc_inventory.md) | NPC and companion ammo use, weapon pickup, death drops, death items and corpse cleanup in FO3/FNV against Fallout 4; what we convert |
| [fallout_leveled_lists.md](reference/fallout_leveled_lists.md) | Leveled list picks, the level used, encounter zone level and lock, cell respawn in FO3/FNV against Fallout 4; what we convert |
| [fallout_water.md](reference/fallout_water.md) | Breath and drowning, swimming, rads from water and drinking in FO3/FNV against Fallout 4; our water spells and creature swim flags |
| [fallout_healing.md](reference/fallout_healing.md) | Medicine and Survival scaling of healing items, natural regeneration, what sleep heals in FO3/FNV against Fallout 4; checked against our Hardcore build |
| [fallout_morale.md](reference/fallout_morale.md) | Confidence and fleeing, Assistance, cowering and yielding, cover in FO3/FNV against Fallout 4; what we convert |
| [fallout_crafting.md](reference/fallout_crafting.md) | FNV's recipe menu and FO3's scripted workbench, repair caps, against our crafting build; adds to the crafting plan and condition doc |
| [fallout_disguises.md](reference/fallout_disguises.md) | FNV faction armor disguises: no engine part, the scripts, pulse and sniffers, what breaks one; checked against our build |
| [fallout_perk_entry_points.md](reference/fallout_perk_entry_points.md) | Census of every perk entry point FO3/FNV use, where FNV applies it, and whether our perks carry it; the dropped ones ranked |
| [fallout_weapon_range.md](reference/fallout_weapon_range.md) | Weapon range (AI only in FNV, damage falloff in FO4), projectile speed, gravity and hitscan; what our guns carry |
| [fallout_map_markers.md](reference/fallout_map_markers.md) | Map marker discovery and XP, ShowMap, the compass, quest target flags in FO3/FNV against Fallout 4; what we convert |
| [fallout_skill_books.md](reference/fallout_skill_books.md) | Skill book points, Comprehension, combat refusal, FNV magazines and Retention, against our books and magazines |
| [fallout_radio.md](reference/fallout_radio.md) | Radio station range types, signal and static, what a station plays, in FO3/FNV against Fallout 4; adds to fo4_radio.md |
| [fallout_offscreen_ai.md](reference/fallout_offscreen_ai.md) | FNV process levels, low-process packages, offscreen travel and catch-up, persistence; what our builds place |
| [fallout_script_timing.md](reference/fallout_script_timing.md) | When FNV runs quest, object and effect scripts (per frame, quest delay, dialogue pause) against FO4 Papyrus; our poll intervals |
| [fallout_npc_stats.md](reference/fallout_npc_stats.md) | NPC and creature health, auto-calc SPECIAL and skills, PC Level Mult recompute, AP in FO3/FNV; our health and skills, spot checks |
| [fallout_ammo_and_mods.md](reference/fallout_ammo_and_mods.md) | FNV ammo effects, ammo per shot, ammo switching and weapon mod slots in the engine, with counts; what our ammo and weapon mods carry |
| [fallout_quests.md](reference/fallout_quests.md) | FNV/FO3 quest flags, stages, Complete and Fail log flags, objectives, stop and complete in the engine against FO4 and our quest records and fragments |
| [fallout_ownership_doors.md](reference/fallout_ownership_doors.md) | FNV/FO3 trespassing, cell and item ownership, owned beds, locked doors, keys and package door flags against FO4 and our cells, references and packages, with counts |
| [fallout_companions.md](reference/fallout_companions.md) | FNV companion wheel buttons (aggressive/passive, wait, distance, ranged/melee, stimpak, trade), companion gear, perks and party size in engine and scripts, against ours |
| [fallout_vendors.md](reference/fallout_vendors.md) | FNV/FO3 merchant chests, caps, what the services bits filter, restock days, vendor repair and hours, against our FO4 vendor factions, with counts |
| [fallout_hit_reactions.md](reference/fallout_hit_reactions.md) | FNV hit reactions (no flinch), knockback force, scripted knockdowns, Kill Impulse, paralysis and No Knockdowns against FO4 stagger and our weapons |
| [fallout_stealth_field.md](reference/fallout_stealth_field.md) | FNV/FO3 Stealth Boys, cloak spells and stealth armor (Chameleon), their detection and refraction look, against FO4 Chameleon and our mapping |
| [fallout_creature_behavior.md](reference/fallout_creature_behavior.md) | FNV/FO3 creature types, CREA flags, rushing, dodging, flying and ranged attacks against our own-rig creatures, with counts |
| [fallout_player_stats.md](reference/fallout_player_stats.md) | Carry weight, movement speed and its penalties, jumping and fall damage, and SPECIAL-derived values in FO3/FNV against Fallout 4; what our converter does |
| [fallout_hardcore_needs.md](reference/fallout_hardcore_needs.md) | FNV Hardcore hunger, thirst and sleep (rates, stages, death) and companions, stimpaks and ammo weight against FO4 Survival; what our converter does |
| [fallout_challenges.md](reference/fallout_challenges.md) | FNV challenges (CHAL): types, what each engine event counts, filters and rewards, a 184-record census, and which ones our build never counts |
| [fallout_music.md](reference/fallout_music.md) | Music types, media location controllers and sets, combat music triggers, day and night, cell and worldspace music in FO3/FNV against Fallout 4; what our converter does |
| [fallout_weather.md](reference/fallout_weather.md) | Weather picks, volatility and transitions, climate and region lists, weather classes and script overrides in FO3/FNV against Fallout 4 and its rad storms; what our converter does |
| [havok_contact_hook.md](reference/havok_contact_hook.md) | **Skyrim (inherited).** The engine's contact callback: classes, slot 8, stable IDs |
| [inherited_converter_rules.md](reference/inherited_converter_rules.md) | **Skyrim (inherited).** Working rules for the Skyrim converter, moved out of CLAUDE.md: game modes, build stages, installs, sources, assets, the navmesh cache, upstream PRs |
| [item_swap_table.md](reference/item_swap_table.md) | **Skyrim (inherited).** Oblivion → Skyrim Item Swap Table (MISC + Ingredients/Food) |
| [morrowind_dialogue_format.md](reference/morrowind_dialogue_format.md) | **Skyrim (inherited).** TES3 DIAL/INFO export vocabulary the Morrowind runtime reads |
| [navmesh_engine_contracts.md](reference/navmesh_engine_contracts.md) | **Partly Skyrim (inherited).** How the pathfinder reads NVNM: neighbour slots, point lookup, lookup grid, clearance |
| [package_ai_contracts.md](reference/package_ai_contracts.md) | **Skyrim (inherited).** PACK / AI Package & CTDA Engine Contracts |
| [pipeline.md](reference/pipeline.md) | **Partly Skyrim (inherited).** Pipeline Reference — orchestration, caching, layout, export format |
| [prior_art_php_scriptconverter.md](reference/prior_art_php_scriptconverter.md) | **Skyrim (inherited).** PHP ScriptConverter (Skyblivion) — Comprehensive Analysis |
| [python_tools.md](reference/python_tools.md) | Python Tools Reference |
| [record_mapping.md](reference/record_mapping.md) | **Skyrim (inherited).** TES4 → TES5 Record Mapping Reference |
| [script_convert_architecture.md](reference/script_convert_architecture.md) | **Partly Skyrim (inherited).** `script_convert/` architecture — read this BEFORE writing any code here |
| [skyrim_commands.md](reference/skyrim_commands.md) | **Skyrim (inherited).** Oblivion's script command table: IDs, names and arguments |
| [skyrim_mountable_actor.md](reference/skyrim_mountable_actor.md) | **Skyrim (inherited).** What makes a Skyrim actor mountable |
| [swf_as2_bytecode.md](reference/swf_as2_bytecode.md) | **Skyrim (inherited).** SWF tag stream and AVM1 actions; how to trace a UI data path |
| [tes4_record_definitions.md](reference/tes4_record_definitions.md) | **Skyrim (inherited).** TES4 (Oblivion) Complete Binary Record Definitions |
| [tes5_import_architecture.md](reference/tes5_import_architecture.md) | **Partly Skyrim (inherited).** `tes5_import/` architecture — read this BEFORE writing any code here |
| [tes5_binary_format.md](reference/tes5_binary_format.md) | **Partly Skyrim (inherited).** Skyrim SE (TES5/SSE) Binary File Format — Exact Layout |
| [tes_runtime_fragments.md](reference/tes_runtime_fragments.md) | **Skyrim (inherited).** CreatureRuntime animation cache fragments — the schema any mod emits |
| [xedit_scripting.md](reference/xedit_scripting.md) | **Skyrim (inherited).** xEdit Scripting Reference (historical) |

## `commentary/`

Why the SHIPPED code is the way it is. Named after the code it explains; opens with `**Code:**`. The DEFAULT.

| Doc | Covers |
|---|---|
| [asset_convert_animation.md](commentary/asset_convert_animation.md) | **Partly Skyrim (inherited).** asset_convert/havok/hkx_anim.py — animation and behaviour graphs |
| [asset_convert_armor.md](commentary/asset_convert_armor.md) | **Skyrim (inherited).** asset_convert/character/body_wrap.py — worn armor, skin and fitting |
| [asset_convert_audio.md](commentary/asset_convert_audio.md) | **Partly Skyrim (inherited).** asset_convert/audio/audio_converter.py - sound and music |
| [asset_convert_bsa.md](commentary/asset_convert_bsa.md) | **Skyrim (inherited).** asset_convert/sources/bsa_pack.py — BSA packing and staging |
| [asset_convert_collision.md](commentary/asset_convert_collision.md) | **Partly Skyrim (inherited).** asset_convert/collision/collision.py — Havok collision |
| [asset_convert_creature.md](commentary/asset_convert_creature.md) | **Skyrim (inherited).** asset_convert/havok/creature_pipeline.py - creature conversion |
| [asset_convert_facegen.md](commentary/asset_convert_facegen.md) | **Skyrim (inherited).** asset_convert/character/facegen_tri.py - faces, skin tone and tints |
| [asset_convert_falloutnv.md](commentary/asset_convert_falloutnv.md) | **Skyrim (inherited).** asset_convert/collision/collision_material_falloutnv.py — FO3/FNV meshes |
| [asset_convert_magic_art.md](commentary/asset_convert_magic_art.md) | **Skyrim (inherited).** asset_convert/nif/magic_art.py - spell effect meshes per phase and hand loops |
| [asset_convert_mod_ingest.md](commentary/asset_convert_mod_ingest.md) | **Partly Skyrim (inherited).** asset_convert/sources/mod_ingest.py - mod archive ingest |
| [asset_convert_nif.md](commentary/asset_convert_nif.md) | **Partly Skyrim (inherited).** asset_convert/nif/nif_converter.py — NIF conversion |
| [asset_convert_shader.md](commentary/asset_convert_shader.md) | **Skyrim (inherited).** asset_convert/nif/nif_converter.py - shader values |
| [asset_convert_speedtree.md](commentary/asset_convert_speedtree.md) | **Partly Skyrim (inherited).** asset_convert/speedtree/spt_generator.py - SpeedTree conversion |
| [asset_convert_terrain.md](commentary/asset_convert_terrain.md) | **Partly Skyrim (inherited).** asset_convert/lod/terrain_lod.py — terrain, LOD and grass |
| [asset_convert_texture.md](commentary/asset_convert_texture.md) | **Partly Skyrim (inherited).** asset_convert/texture/parallax.py — textures, shaders and parallax |
| [asset_convert_ui.md](commentary/asset_convert_ui.md) | **Skyrim (inherited).** asset_convert/ui/ui_menus.py - Oblivion UI in Skyrim |
| [character_rules.md](commentary/character_rules.md) | **Skyrim (inherited).** character_rules/, tools/release/make_character_rules_esp.py - a converted game's leveling for the player |
| [ck_exe_disassembly.md](commentary/ck_exe_disassembly.md) | **Skyrim (inherited).** tools/disasm/ - CreationKit.exe as a source |
| [ck_navmesh_generation.md](commentary/ck_navmesh_generation.md) | **Skyrim (inherited).** tools/navmesh/ - how the CK generates navmesh |
| [ck_reference_init_hang.md](commentary/ck_reference_init_hang.md) | **Skyrim (inherited).** tes5_import/base/writer.py - the CK reference-init hang |
| [ck_vs_game_missing_objects.md](commentary/ck_vs_game_missing_objects.md) | **Skyrim (inherited).** tes5_import/ - objects in the CK, missing in game |
| [ck_warnings.md](commentary/ck_warnings.md) | **Skyrim (inherited).** tes5_import/ - what the CK complains about |
| [core_run_log.md](commentary/core_run_log.md) | core/run_log.py - per-run logs and their profiling timestamps |
| [core_setup_check.md](commentary/core_setup_check.md) | TES Auto-Convert.cmd, core/setup_check.py - the launcher and its install checks |
| [ingame_testing.md](commentary/ingame_testing.md) | **Skyrim (inherited).** tools/dialog/ - in-game test methodology |
| [morrowind_runtime.md](commentary/morrowind_runtime.md) | **Skyrim (inherited).** tes_runtime/morrowind/, external/openmw/ - Morrowind dialogue and MWScript in-engine |
| [performance.md](commentary/performance.md) | **Partly Skyrim (inherited).** the whole pipeline - performance and parallelism |
| [script_convert.md](commentary/script_convert.md) | **Partly Skyrim (inherited).** script_convert/ - TES4 script to Papyrus |
| [script_convert_morrowind.md](commentary/script_convert_morrowind.md) | **Skyrim (inherited).** script_convert/ - what TES3 scripts do differently |
| [tes4_export_falloutnv.md](commentary/tes4_export_falloutnv.md) | **Partly Skyrim (inherited).** tes4_export/record_types/falloutnv.py - FO3/FNV export deltas |
| [tes4_export_morrowind.md](commentary/tes4_export_morrowind.md) | **Skyrim (inherited).** tes4_export/tes3_reader.py, export_morrowind.py - TES3 export and Morroblivion compatibility |
| [tes5_import_character_data.md](commentary/tes5_import_character_data.md) | **Partly Skyrim (inherited).** tes5_import/character_data.py - the character data file |
| [tes5_import_conditions.md](commentary/tes5_import_conditions.md) | **Skyrim (inherited).** tes5_import/base/conditions.py - CTDA translation |
| [tes5_import_dialogue.md](commentary/tes5_import_dialogue.md) | **Skyrim (inherited).** tes5_import/dialogue/converter.py - dialogue and voice |
| [tes5_import_actors.md](commentary/tes5_import_actors.md) | **Skyrim (inherited).** tes5_import/record_types/actor_common.py, npc.py, creature.py - actor conversion |
| [tes5_import_falloutnv_actors.md](commentary/tes5_import_falloutnv_actors.md) | **Partly Skyrim (inherited).** tes5_import/record_types/actors_falloutnv.py - FO3/FNV actor templates |
| [tes5_import_landscape.md](commentary/tes5_import_landscape.md) | **Skyrim (inherited).** tes5_import/record_types/region.py - REGN, LSCR and WATR |
| [tes5_import_magic.md](commentary/tes5_import_magic.md) | **Skyrim (inherited).** tes5_import/record_types/magic.py - magic conversion |
| [tes5_import_mod_merge.md](commentary/tes5_import_mod_merge.md) | **Skyrim (inherited).** tes5_import/overrides/manifest.py - merging a mod stack |
| [tes5_import_navmesh.md](commentary/tes5_import_navmesh.md) | **Skyrim (inherited).** tes5_import/navmesh/ - PGRD to NAVM, LAND and worldspace |
| [tes5_import_override.md](commentary/tes5_import_override.md) | **Skyrim (inherited).** tes5_import/overrides/nested.py - plugins with masters |
| [tes5_import_pipeline.md](commentary/tes5_import_pipeline.md) | **Skyrim (inherited).** tes5_import/pipeline*.py - phase ordering and the finalize pass |
| [tes5_import_package.md](commentary/tes5_import_package.md) | **Skyrim (inherited).** tes5_import/packages/converter.py - AI packages |
| [tes5_import_quest.md](commentary/tes5_import_quest.md) | **Skyrim (inherited).** tes5_import/base/object_scripts.py - quests and quest scripts |
| [tes5_import_sound.md](commentary/tes5_import_sound.md) | **Skyrim (inherited).** tes5_import/record_types/sound.py - SOUN, SNDR and SOPM |
| [tes5_import_world.md](commentary/tes5_import_world.md) | **Skyrim (inherited).** tes5_import/record_types/world.py - CELL, WRLD and placed references |
| [tes5_import_weather.md](commentary/tes5_import_weather.md) | **Skyrim (inherited).** tes5_import/record_types/world.py - weather and climate |
| [tesgameselect.md](commentary/tesgameselect.md) | **Skyrim (inherited).** tools/release/make_game_select_esp.py, TESGameSelect/ - the new-game menu, held openings, starting gear and the Elder Scroll travel item |
| [tes_runtime_alchemy.md](commentary/tes_runtime_alchemy.md) | **Skyrim (inherited).** tes_runtime/tes/alchemy*.cpp, tes_runtime/tes/crafting.cpp, tes5_import/record_types/apparatus.py - alchemy apparatus open Skyrim's menu and scale the potion; the shared crafting bench |
| [tes_runtime_character.md](commentary/tes_runtime_character.md) | **Skyrim (inherited).** tes_runtime/tes/character_*.cpp - Skyrim's skill rates and leveling under a converted game's rules |
| [tes_runtime_crime.md](commentary/tes_runtime_crime.md) | **Skyrim (inherited).** tes_runtime/tes/crime.cpp, tes5_import/record_types/crime.py - bounty realms, jails and the arrest |
| [tes_runtime_guns.md](commentary/tes_runtime_guns.md) | **Skyrim (inherited).** tes_runtime/fallout/fire.cpp - the gun shot, reload key and ammo restriction in FalloutRuntime |
| [tes_runtime_journal.md](commentary/tes_runtime_journal.md) | **Skyrim (inherited).** tes_runtime/tes/journal_objectives.cpp, asset_convert/ui/journal_patch.py - a clicked quest objective shows its stage's text |
| [tools_live_session_report.md](commentary/tools_live_session_report.md) | **Skyrim (inherited).** tools/live/session_report + the F7 mark key - a play-test session checked against the source game's packages, quests and dialogue |
| [tools_preflight.md](commentary/tools_preflight.md) | **Partly Skyrim (inherited).** tools/validate/preflight - stuck quest stages, red error markers and FormID drift, found before play |
| [version_upgrade_planning.md](commentary/version_upgrade_planning.md) | **Skyrim (inherited).** version.py - which steps a new release owes |

## `plans/`

Designed, NOT yet built. Opens with `Status: PLAN`. Becomes commentary when built.

| Doc | Covers |
|---|---|
| [character_sheet.md](plans/character_sheet.md) | **Skyrim (inherited).** Character sheet in TESRuntime: attributes, legacy skills, Nehrim leveling takeover; converter bugs found on the way |
| [horse_rideability.md](plans/horse_rideability.md) | **Skyrim (inherited).** Rideable Horse Conversion: Oblivion CREA → Skyrim Mountable Actor |
| [navmesh_lattice.md](plans/navmesh_lattice.md) | **Skyrim (inherited).** Lattice navmesh generator: collision columns grown from the pathgrid (experimental, opt-in via `--navmesh-generator lattice`) |
| [morrowind_object_scripts.md](plans/morrowind_object_scripts.md) | **Skyrim (inherited).** Move TES3 object scripts off the lossy Papyrus path onto the vendored interpreter |
| [in_app_update.md](plans/in_app_update.md) | **Skyrim (inherited).** In-app update: download only what changed — design plan |
| [vanilla_creature_swap.md](plans/vanilla_creature_swap.md) | **Skyrim (inherited).** Plan — "Vanilla Creature Swap" ESP generator + GUI |
| [vanilla_item_swap.md](plans/vanilla_item_swap.md) | **Skyrim (inherited).** Plan — "Vanilla Item Swap" (ingredients, food, clutter) + preview renderer |

## `fork/`

This fork's own plans, research and finished designs. [fork/ROADMAP.md](fork/ROADMAP.md)
is the index and the only place their status is kept; a new fork plan goes there, not in `plans/`.

- [fork/fo4_furniture_viewer.md](fork/fo4_furniture_viewer.md): the furniture and idle viewer, which shows where a converted NPC's body lands on each FNV furniture and in each FNV idle beside FNV's own, among what stands around, without a build
- [fork/fo4_creature_viewer.md](fork/fo4_creature_viewer.md): the creature viewer, which shows and checks any converted own-rig creature beside FNV's original, clip by clip, without a build
- [fork/fo4_gun_hold_viewer.md](fork/fo4_gun_hold_viewer.md): the gun hold viewer, which shows and measures how a body holds any converted gun in third person, without a build
- [fork/fo4_plan_aim_sway.md](fork/fo4_plan_aim_sway.md): FNV gun sway against the shot cone, and how aiming, crouching and skill can tighten it on Fallout 4

## `audits/`

A dated sweep over a corpus, with counts. Frozen once written; a re-audit is a NEW file.

| Doc | Covers |
|---|---|
| [aggression_faction.md](audits/aggression_faction.md) | **Skyrim (inherited).** Aggression / Ally / Enemy Conversion Audit |
| [ck_warnings.md](audits/ck_warnings.md) | **Skyrim (inherited).** CK Warnings Audit — Oblivion.esm |
| [edit_gate_refusals.md](audits/edit_gate_refusals.md) | What agents hit at the code-rules and shell gates, the four shell holes closed, and a replay of the fix |
| [diagnosis_sources.md](audits/diagnosis_sources.md) | **Skyrim (inherited).** Which sources actually solved bugs, from 46 fixes across 35 sessions — the evidence for CLAUDE.md's source order |
| [fallout_nv_quests.md](audits/fallout_nv_quests.md) | **Skyrim (inherited).** Quest completability audit of FalloutNV.esm: the walkthrough's Fallout fixes, and five bug classes with counts |
| [fo4_build_speed_day_2026-11-10.md](audits/fo4_build_speed_day_2026-11-10.md) | The build-speed work and queue rerun of 2026-11-10: times before and after, six defects fixed, what is open, deployed and untested |
| [fo4_overnight_build_2026-11-10.md](audits/fo4_overnight_build_2026-11-10.md) | One night's FO4 queue (base game and 12 mods): each failure, and which stages and caches the 6 hours went to |
| [fallout_nv_mesh_conversion.md](audits/fallout_nv_mesh_conversion.md) | **Skyrim (inherited).** Fallout NV / FO3 mesh conversion — what already works, and the particle-NIF defect |
| [morroblivion_mesh_axis_rotation.md](audits/morroblivion_mesh_axis_rotation.md) | **Skyrim (inherited).** Morroblivion's hand-authored pitch and Z re-seat fixes, and which a dependent plugin must re-apply |
| [morrowind_opcode_testplan.md](audits/morrowind_opcode_testplan.md) | **Skyrim (inherited).** The fewest TR_Mainland quests that exercise every MWScript opcode, with quest giver and `coc` target |
| [morrowind_opcode_testplan_morrowind.md](audits/morrowind_opcode_testplan_morrowind.md) | **Skyrim (inherited).** The same opcode test plan over Morrowind.esm's journal quests |
| [morrowind_opcode_testplan_merged.md](audits/morrowind_opcode_testplan_merged.md) | **Skyrim (inherited).** One opcode test plan over Morrowind.esm and TR_Mainland.esm's quests together |
| [mwscript_opcodes.md](audits/mwscript_opcodes.md) | **Skyrim (inherited).** Which of MWScript's 298 commands MorrowindRuntime implements, by call-site cost |
| [oblivion_native_script_runtime.md](audits/oblivion_native_script_runtime.md) | **Skyrim (inherited).** TES4 commands a native script runtime would need beyond MorrowindRuntime, by call-site cost |
| [package_conversion.md](audits/package_conversion.md) | **Skyrim (inherited).** PACK Conversion Audit — 2026-08-17 |
| [preexisting_test_failures.md](audits/preexisting_test_failures.md) | **Skyrim (inherited).** 50 tests failing on clean `master`, and why |
| [quest.md](audits/quest.md) | **Skyrim (inherited).** Quest Completability Audit — Oblivion.esm conversion |
| [quest_script_conversion.md](audits/quest_script_conversion.md) | **Skyrim (inherited).** Quest Script Conversion Audit |
| [fo4_fo3_preflight_2026-11-19.md](audits/fo4_fo3_preflight_2026-11-19.md) | First preflight triage of the FO3 whole-map FO4 build: counts before and after, ten confirmed bug classes, three audit fixes, what is still open |
| [fo4_redo_audit_2026-11-23.md](audits/fo4_redo_audit_2026-11-23.md) | Early FO4 work that newer machinery now does better, ranked: script natives, Elric and CK FaceGen fallbacks, Caprica's misses, off-Windows blockers |
| [fo4_fnv_stage_sweep.md](audits/fo4_fnv_stage_sweep.md) | FNV stage sweep on Fallout 4 (2026-11-18): 350 cases, 85 failed checks sorted into bugs, faithful errors and sweep limits |
| [skse_conversion.md](audits/skse_conversion.md) | **Skyrim (inherited).** SKSE / OBSE Convertibility Audit — Grounded in the Original Nehrim Scripts |
| [worldspace_havok_range.md](audits/worldspace_havok_range.md) | **Skyrim (inherited).** Worldspace extents vs the Havok ±64-cell band; why recentering does not help |

## `assets/`

Non-prose files. `banner.png` and `favicon.ico` are loaded at RUNTIME by `gui.py`.
