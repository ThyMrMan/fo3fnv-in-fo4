# docs/ — where documentation goes

> **Some docs here are inherited.** This repo (FO3/FNV → Fallout 4) was copied
> from an Oblivion/Morrowind → Skyrim converter. That converter is gone; the
> tag [`skyrim-pipeline-last`](https://github.com/ThyMrMan/fo3fnv-in-fo4/tree/skyrim-pipeline-last)
> is the last commit with it and its docs. A row marked **Inherited** explains
> shared code the Fallout 4 build still uses, so it may use Skyrim names and
> Oblivion examples and name modules that are gone. A path under `tes4_export/`,
> `tes5_import/` or `tes_runtime/` is one of those: look in the tag. What was
> kept moved to `fo3fnv_export/`, `record_convert/` and `fo4_runtime/`. Unmarked
> docs describe Fallout 4. Status is in [fork/ROADMAP.md](fork/ROADMAP.md).

Sorted by KIND, not by subject: the big files all span several subjects, but an
agent always knows which KIND it just produced.

## Where does my new document go?

1. Describes a format or contract that exists independent of our code? → `reference/`
2. Describes work not yet done? → `plans/`, with `Status: PLAN` on line 2
3. A dated count over a corpus? → `audits/`
4. Explains code that EXISTS? → `commentary/`, named `<package>_<subsystem>.md`

**Naming:** `lower_snake_case.md`, named for its SUBJECT only. No ALLCAPS, no
`Title_Case`, no dates, and **no kind suffix** — the folder already states the
kind. `audits/edit_gate_refusals.md`, not `..._audit.md`;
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
| [address_library_formats.md](reference/address_library_formats.md) | **Inherited.** Address Library database formats 1/2/5, and why VR resolves by signature |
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
| [navmesh_engine_contracts.md](reference/navmesh_engine_contracts.md) | **Inherited.** How the pathfinder reads NVNM: neighbour slots, point lookup, lookup grid, clearance |
| [pipeline.md](reference/pipeline.md) | The export: its commands, where plugins are found, the text format, the `export/` folders |
| [python_tools.md](reference/python_tools.md) | Python Tools Reference |
| [script_convert_architecture.md](reference/script_convert_architecture.md) | **Inherited.** `script_convert/` architecture — read this BEFORE writing any code here |
| [swf_as2_bytecode.md](reference/swf_as2_bytecode.md) | **Inherited.** SWF tag stream and AVM1 actions; how to trace a UI data path |
| [tes5_binary_format.md](reference/tes5_binary_format.md) | **Inherited.** Skyrim SE (TES5/SSE) Binary File Format — Exact Layout |
| [fo4_runtime_fragments.md](reference/fo4_runtime_fragments.md) | **Inherited.** CreatureRuntime animation cache fragments — the schema any mod emits |

## `commentary/`

Why the SHIPPED code is the way it is. Named after the code it explains; opens with `**Code:**`. The DEFAULT.

| Doc | Covers |
|---|---|
| [asset_convert_animation.md](commentary/asset_convert_animation.md) | **Inherited.** asset_convert/havok/hkx_anim.py — animation and behaviour graphs |
| [asset_convert_armor.md](commentary/asset_convert_armor.md) | **Inherited.** asset_convert/character/body_wrap.py — worn armor, skin and fitting |
| [asset_convert_audio.md](commentary/asset_convert_audio.md) | **Inherited.** asset_convert/audio/audio_converter.py - sound and music |
| [asset_convert_collision.md](commentary/asset_convert_collision.md) | **Inherited.** asset_convert/collision/collision.py — Havok collision |
| [asset_convert_creature.md](commentary/asset_convert_creature.md) | **Inherited.** asset_convert/havok/creature_pipeline.py - creature conversion |
| [asset_convert_facegen.md](commentary/asset_convert_facegen.md) | **Inherited.** asset_convert/character/facegen_tri.py - faces, skin tone and tints |
| [asset_convert_falloutnv.md](commentary/asset_convert_falloutnv.md) | **Inherited.** asset_convert/collision/collision_material_falloutnv.py — FO3/FNV meshes |
| [asset_convert_mod_ingest.md](commentary/asset_convert_mod_ingest.md) | **Inherited.** asset_convert/sources/mod_ingest.py - mod archive ingest |
| [asset_convert_nif.md](commentary/asset_convert_nif.md) | **Inherited.** asset_convert/nif/nif_converter.py — NIF conversion |
| [asset_convert_shader.md](commentary/asset_convert_shader.md) | **Inherited.** asset_convert/nif/nif_converter.py - shader values |
| [asset_convert_speedtree.md](commentary/asset_convert_speedtree.md) | **Inherited.** asset_convert/speedtree/spt_generator.py - SpeedTree conversion |
| [asset_convert_terrain.md](commentary/asset_convert_terrain.md) | **Inherited.** asset_convert/lod/terrain_lod.py — terrain, LOD and grass |
| [asset_convert_texture.md](commentary/asset_convert_texture.md) | **Inherited.** asset_convert/texture/parallax.py — textures, shaders and parallax |
| [asset_convert_ui.md](commentary/asset_convert_ui.md) | **Inherited.** asset_convert/ui/ui_menus.py - Oblivion UI in Skyrim |
| [character_rules.md](commentary/character_rules.md) | **Inherited.** character_rules/, tools/release/make_character_rules_esp.py - a converted game's leveling for the player |
| [ck_reference_init_hang.md](commentary/ck_reference_init_hang.md) | **Inherited.** record_convert/base/writer.py - the CK reference-init hang |
| [ck_warnings.md](commentary/ck_warnings.md) | **Inherited.** record_convert/ - what the CK complains about |
| [core_run_log.md](commentary/core_run_log.md) | core/run_log.py - per-run logs and their profiling timestamps |
| [morrowind_runtime.md](commentary/morrowind_runtime.md) | **Inherited.** tes_runtime/morrowind/, external/openmw/ - Morrowind dialogue and MWScript in-engine |
| [performance.md](commentary/performance.md) | **Inherited.** the whole pipeline - performance and parallelism |
| [script_convert.md](commentary/script_convert.md) | **Inherited.** script_convert/ - TES4 script to Papyrus |
| [fo3fnv_export_records.md](commentary/fo3fnv_export_records.md) | **Inherited.** fo3fnv_export/record_types/falloutnv.py - FO3/FNV export deltas |
| [fo3fnv_export_morrowind.md](commentary/fo3fnv_export_morrowind.md) | **Inherited.** fo3fnv_export/tes3_reader.py, export_morrowind.py - TES3 export and Morroblivion compatibility |
| [record_convert_character_data.md](commentary/record_convert_character_data.md) | **Inherited.** tes5_import/character_data.py - the character data file |
| [record_convert_conditions.md](commentary/record_convert_conditions.md) | **Inherited.** record_convert/base/conditions.py - CTDA translation |
| [record_convert_dialogue.md](commentary/record_convert_dialogue.md) | **Inherited.** record_convert/dialogue/converter.py - dialogue and voice |
| [record_convert_actors.md](commentary/record_convert_actors.md) | **Inherited.** record_convert/record_types/actor_common.py, npc.py, creature.py - actor conversion |
| [record_convert_falloutnv_actors.md](commentary/record_convert_falloutnv_actors.md) | **Inherited.** record_convert/record_types/actors_falloutnv.py - FO3/FNV actor templates |
| [record_convert_landscape.md](commentary/record_convert_landscape.md) | **Inherited.** tes5_import/record_types/region.py - REGN, LSCR and WATR |
| [record_convert_magic.md](commentary/record_convert_magic.md) | **Inherited.** tes5_import/record_types/magic.py - magic conversion |
| [record_convert_navmesh.md](commentary/record_convert_navmesh.md) | **Inherited.** record_convert/navmesh/ - PGRD to NAVM, LAND and worldspace |
| [record_convert_override.md](commentary/record_convert_override.md) | **Inherited.** tes5_import/overrides/nested.py - plugins with masters |
| [record_convert_pipeline.md](commentary/record_convert_pipeline.md) | **Inherited.** record_convert/pipeline*.py - phase ordering and the finalize pass |
| [record_convert_package.md](commentary/record_convert_package.md) | **Inherited.** tes5_import/packages/converter.py - AI packages |
| [record_convert_quest.md](commentary/record_convert_quest.md) | **Inherited.** tes5_import/base/object_scripts.py - quests and quest scripts |
| [record_convert_world.md](commentary/record_convert_world.md) | **Inherited.** tes5_import/record_types/world.py - CELL, WRLD and placed references |
| [record_convert_weather.md](commentary/record_convert_weather.md) | **Inherited.** tes5_import/record_types/world.py - weather and climate |
| [fo4_runtime_crime.md](commentary/fo4_runtime_crime.md) | **Inherited.** tes_runtime/tes/crime.cpp, tes5_import/record_types/crime.py - bounty realms, jails and the arrest |
| [fo4_runtime_guns.md](commentary/fo4_runtime_guns.md) | **Inherited.** tes_runtime/fallout/fire.cpp - the gun shot, reload key and ammo restriction in FalloutRuntime |
| [tools_preflight.md](commentary/tools_preflight.md) | **Inherited.** tools/validate/preflight - stuck quest stages, red error markers and FormID drift, found before play |

## `plans/`

Designed, NOT yet built, Fallout 4 plans included. Opens with `Status: PLAN`. When it is built, its doc
moves beside the others that explain code. Status is kept in [fork/ROADMAP.md](fork/ROADMAP.md).

| Doc | Covers |
|---|---|
| [appearance_compare_tool.md](plans/appearance_compare_tool.md) | A stand-alone tool that shows every NPC two load orders change, side by side |
| [dialogue_menu_mod.md](plans/dialogue_menu_mod.md) | Our dialogue menu as a mod for any Fallout 4 load order |
| [dynamic_collision_mod.md](plans/dynamic_collision_mod.md) | An F4SE mod: an actor's collision that changes with its pose |
| [fo4_after_ck_ideas.md](plans/fo4_after_ck_ideas.md) | Ideas opened up by building without the Creation Kit; a few are built |
| [fo4_autoplay.md](plans/fo4_autoplay.md) | Unattended play-test runs; the quest check was built another way |
| [fo4_load_order.md](plans/fo4_load_order.md) | Ordering and patching converted mods against each other |
| [fo4_modlists.md](plans/fo4_modlists.md) | Converting a whole FO3 or FNV modlist |
| [fo4_own_modlist.md](plans/fo4_own_modlist.md) | Our own New Vegas modlist: what is in, maybe and out, and why |
| [fo4_release_1_0.md](plans/fo4_release_1_0.md) | What 1.0 means (both games played through by hand), the public release before it, and the tracks after it |
| [fo4ification.md](plans/fo4ification.md) | Fallout 4's own systems (combat, Survival, more) as a later, optional layer over the faithful conversion |
| [fo4_plan_effects.md](plans/fo4_plan_effects.md) | Perks, challenges and effects that need combat-hit events |
| [fo4_plan_standin_leftovers.md](plans/fo4_plan_standin_leftovers.md) | What converted items still inherit from their Fallout 4 template; phases 1 and 3 built another way |
| [fo4_regression.md](plans/fo4_regression.md) | Finding from the build itself what stopped working |
| [kill_cams.md](plans/kill_cams.md) | Kill cams on converted weapons: Skyrim's problem, and a play-test check for Fallout 4 |
| [character_sheet.md](plans/character_sheet.md) | **Inherited.** Character sheet in TESRuntime: attributes, legacy skills, Nehrim leveling takeover; converter bugs found on the way |

## `fork/`

How the Fallout 4 converter works: one page per system, cited by its code.
[fork/ROADMAP.md](fork/ROADMAP.md) lists them all and is the only place a
feature's status is kept; bugs are in
[GitHub issues](fork/issue_tracking.md).

| Where | Holds |
|---|---|
| `fork/*.md` | Pages the code cites, and the working pages: the roadmap, handoff, test round, drift list and development log. Several still have `plan` in the name: the code cites them, so they kept it |
| `fork/research/` | What was found out before building, or about other people's tools |
| `fork/done/` | Replaced pages, kept as a record. Don't update them |
| `plans/` | A plan no code cites yet |

Moving a page that code cites changes the bytes of that code, which makes the
build caches keyed by it rebuild. Move one only along with a code change there.

- [fork/fo4_furniture_viewer.md](fork/fo4_furniture_viewer.md): the furniture and idle viewer, which shows where a converted NPC's body lands on each FNV furniture and in each FNV idle beside FNV's own, among what stands around, without a build
- [fork/fo4_creature_viewer.md](fork/fo4_creature_viewer.md): the creature viewer, which shows and checks any converted own-rig creature beside FNV's original, clip by clip, without a build
- [fork/fo4_model_compare.md](fork/fo4_model_compare.md): the model compare tool, which shows two versions of a placed object (FNV's, an upscale pack's, a replacer mod's) on either side of a slider, as a build would convert them, without a build
- [fork/fo4_swap_variety.md](fork/fo4_swap_variety.md): the variety add-on, which turns Base Object Swapper mods for New Vegas (a random look per placed crate, bedroll or barrel) into an optional add-on for a built game
- [fork/fo4_face_viewer.md](fork/fo4_face_viewer.md): the face viewer, which shows any converted person's face, as built and in other shapes, beside FNV's own, without a build
- [fork/fo4_hair_shading.md](fork/fo4_hair_shading.md): Fallout 4's hair highlight, read from its shaders, and why converted hair has no flow map
- [fork/fo4_gun_hold_viewer.md](fork/fo4_gun_hold_viewer.md): the gun hold viewer, which shows and measures how a body holds any converted gun in third person, without a build
- [fork/fo4_plan_aim_sway.md](fork/fo4_plan_aim_sway.md): FNV gun sway against the shot cone, and how aiming, crouching and skill can tighten it on Fallout 4
- [fork/fo4_distant_detail_plan.md](fork/fo4_distant_detail_plan.md): distant trees, the object atlas, a grass tint and terrain shadow maps, each measured and judged
- [fork/fo4_shader_mods.md](fork/fo4_shader_mods.md): what Community Shaders and ray tracing mods read from our files, what they would misread, and what to build for them
- [fork/fo4_texture_upscale_plan.md](fork/fo4_texture_upscale_plan.md): optional local texture upscaling against ready-made texture packs: census, sizes, models and licenses, and the steps

## `audits/`

A dated sweep over a corpus, with counts. Frozen once written; a re-audit is a NEW file.

| Doc | Covers |
|---|---|
| [edit_gate_refusals.md](audits/edit_gate_refusals.md) | What agents hit at the code-rules and shell gates, the four shell holes closed, and a replay of the fix |
| [fo4_build_speed_day_2026-11-10.md](audits/fo4_build_speed_day_2026-11-10.md) | The build-speed work and queue rerun of 2026-11-10: times before and after, six defects fixed, what is open, deployed and untested |
| [fo4_overnight_build_2026-11-10.md](audits/fo4_overnight_build_2026-11-10.md) | One night's FO4 queue (base game and 12 mods): each failure, and which stages and caches the 6 hours went to |
| [fo4_fo3_preflight_2026-11-19.md](audits/fo4_fo3_preflight_2026-11-19.md) | First preflight triage of the FO3 whole-map FO4 build: counts before and after, ten confirmed bug classes, three audit fixes, what is still open |
| [fo4_redo_audit_2026-11-23.md](audits/fo4_redo_audit_2026-11-23.md) | Early FO4 work that newer machinery now does better, ranked: script natives, Elric and CK FaceGen fallbacks, Caprica's misses, off-Windows blockers |
| [fo4_fnv_stage_sweep.md](audits/fo4_fnv_stage_sweep.md) | FNV stage sweep on Fallout 4 (2026-11-18): 350 cases, 85 failed checks sorted into bugs, faithful errors and sweep limits |
