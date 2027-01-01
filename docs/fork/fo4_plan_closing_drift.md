# Closing the drift: what the conversion still lacks, in groups (PLAN 2026-11-29)

Every gap left between Fallout 3 / New Vegas and their Fallout 4 build, in
one list, and how to close them in groups that share one change. 16 of the
18 groups are built at least in part, [G7](#g7) in part and [G13](#g13) not
([what is left](#left)). Status lives in [ROADMAP.md](ROADMAP.md) only; the per-system detail of each accepted
difference stays in [fo4_drift.md](fo4_drift.md).

The list comes from the roadmap, the drift table and five investigations
run on 2026-11-29 (packages and enemy AI; animation and models; perks,
character and companions; sound and world; scripts and dialogue). Each
investigation checked its gaps against the code and the exports; the
counts below were measured then. "Not played" means built but never seen
in game.

## Contents

- [1. Stale entries found](#stale)
- [2. The gaps](#gaps)
- [3. Groups that close them](#groups)
- [4. What is left](#left) and [the order it was planned in](#order)
- [5. Asks](#asks)
- [6. Left as drift](#kept)

## <a id="stale"></a>1. Stale entries found

These docs said a gap was open that the code had already closed, or
counted it wrong. Each was corrected where it lives.

| Said | In fact | Evidence |
|---|---|---|
| 85 daily routines left out | 17 in FalloutNV.esm, 3 in Fallout3.esm, 1 to 5 per DLC | `temp/fo4_readiness/*.json`, 2026-11-28 builds |
| Super mutants with shotguns, gatling lasers, grenade launchers fight unarmed | Mapped to the hunting rifle and minigun classes (not played) | `spike/mutant_subgraphs.py` `NEAREST` |
| Placed corpses' poses dropped | FNV's pose is written, else a vanilla corpse's; only robots (19, no ragdoll in FO4's robot skeleton) and others whose bones don't match are left out | `spike/ragdoll_pose.py` `subrecords` |
| Mantis egg-sac debris missing | Written as FNV's own debris (not played) | `spike/destruction.py` `debris_of` |
| Comprehension's extra point missing | Built: `F3NV_SkillBook` adds `Bonuses` per perk (not played) | `spike/readables.py`, `F3NV_SkillBook.psc` |
| Ammo DR effects not converted | No FNV ammo effect is a DR effect (AMEF types 0, 2, 3, 4, 5 only) | `export/*/AMEF.txt` |
| `PlayBink` unconverted | Converted to `Game.PlayBink` for movies the build ships | `script_convert/commands_falloutnv.py` |
| 29 perk effects with no FO4 counterpart | About 21: item condition, Jury Rigging and casings are built | [perks census](fo4_perks.md#census) |
| 6 idle markers with no gesture | 7 creature markers (70 placed: protectron 55, Mr. Gutsy 15), empty because those creatures have no rig of their own | [own markers](fo4_idles.md#own-markers) |
| 30 armors with no world model | 24 | [audit](../audits/fo4_redo_audit_2026-11-23.md#armors) |
| No walla sound | No FalloutNV.esm acoustic space sets one (Fallout 3 not measured) | `export/FalloutNV.esm/ASPC.txt` |

## <a id="gaps"></a>2. The gaps

Kind: **not converted** (the original's content or rule is missing),
**FO4's** (Fallout 4's own version stands in), **not played** (built,
unconfirmed). The last column is the [group](#groups) that closes it.

### Enemy AI and NPC behavior

| Gap | Kind | Group |
|---|---|---|
| Andy and the Vault 101 family attack whoever a script makes hostile: FNV's PlayerFaction is FO4's, which is an enemy of `PlayerEnemyFaction` | built 2026-11-29, not played | [G1](#g1) |
| 17 routines left out in FNV: 9 looting Finds (prospectors, Horner's foraging), 2 seat targets, 2 flee-by-location, 4 conditions "never true in this build" | built 2026-11-29, not played; RL3's two and the Khan messenger stay out | [G2](#g2) |
| Looting packages don't loot | built 2026-11-29, not played | [G2](#g2) |
| Package flags dropped: No Idle Anims (29), Pretend In Combat (53), No Warn/Attack (250), Avoid Radiation (659) | built 2026-11-29, not played | [G2](#g2) (Avoid Radiation stays drift) |
| Script `UseWeapon` (8 sites) fires without aiming; package timers (`SetPackDuration`, 12) | built, not played | [G2](#g2), timers [G16](#g16) |
| Package-level combat styles (14 packages) | built 2026-11-29, not played | [G2](#g2) |
| Combat styles all started from FO4's default style, so creatures lost their stand-in's (deathclaws' charge) | built 2026-11-30, not played; rig and speaker creatures keep FO4's default | [G3](#g3) |
| Continue During Combat kept only for Guard packages (399 packages set it); Cowardly actors' Patrols and creatures built 2026-11-30, not played | fighters' Patrols, Travel and Follow stay FO4's | [G4](#g4) |
| Navmesh cover: FNV's cover edges are FO4 cover (built 2026-11-30, not played); how far an actor steps out is vanilla's most common distance (FNV stores none) | built | [G5](#g5) |
| Own-rig staggers (built 2026-11-30, not played): 9 of 13 rigs; the nightstalker, queen ant, raven and spore plant have no clip to play | built | [G6](#g6) |

### Animation and models

| Gap | Kind | Group |
|---|---|---|
| 14 guns with no third-person animation (built 2026-11-30, not played; 8 laser guns' first person and 2 launchers' third were dead) | built | [G7](#g7) |
| Melee and unarmed play FO4's moves | FNV's clips and unarmed special moves built, not played ([clips](fo4_combat_feel.md#attack-clips)); swings on the move are FO4's in third person | [G7](#g7), [G9](#g9) |
| Weapon-out ambient idles | not converted | [G7](#g7) |
| Super mutants wear FNV's armor over FO4's body | FO4's | [G7](#g7), last |
| 7 creature idle markers empty (protectrons, Mr. Gutsy) | converted 2026-12-31, not built ([creatures](fo4_idles.md#creatures)) | [G6](#g6) with robot rigs |
| Robots' corpse poses (19) | not converted | left as drift |
| 13 armors on other slots and 2 with no FNV worn model keep FO4's worn model; 24 keep FO4's ground model | FNV's, built 2026-11-30, not played; the 11 pieces with no worn model keep FO4's | [G8](#g8) |
| 10 aid items are Fallout4.esm's own (Stimpak, Med-X, Rad-X, blood pack, Cram, Pork n' Beans, Sugar Bombs, bobby pin, Vault 21 suit, one more) | 8 FNV's, built 2026-11-30, not played; the bobby pin and Pip-Boy stay FO4's | [G8](#g8) |
| Projectiles, explosions and destruction show FO4's models, lights and impacts | FNV's, built 2026-11-30, not played; bullets, flamers and 2 beams keep FO4's model | [G8](#g8) |

### Character, perks and companions

| Gap | Kind | Group |
|---|---|---|
| About 21 perk effects: attack speed, aiming speed, Run 'n Gun, Long Haul, unarmed specials, Miss Fortune, equip speed | built 2026-11-30, not played: attack speed, Run 'n Gun, Long Haul, Miss Fortune, the unarmed special moves. Left: equip speed | [G9](#g9), attack speed [G12](#g12) |
| Defender DT perks (Stonewall, Hit the Deck) on another tab | built 2026-11-30, not played | [G10](#g10) |
| 38 of 105 challenges: damage dealt, hits by body part, criticals, cripples, knockdowns, barter and healing totals | built 2026-11-30, not played: 36 of them (2 left: disintegrations, dismembered limbs) | [G9](#g9) (totals), [G11](#g11) (hits) |
| Companion wheel (wait, follow distance, aggression, ranged or melee, inventory, stimpak) | FO4's | [G13](#g13) |
| Companion barks on events FO4 doesn't report (poisoned, on fire, weapon broke, used a doctor's bag, weapon or armor ineffective, knocked back) | built 2026-11-30, not played: doctor's bag, weapon ineffective, knocked back, crippled | [G9](#g9), [G11](#g11) |
| Creature combat skill lacks FNV's level term | built ([G1](#g1)), not played | [G9](#g9) |
| Hardcore: aid item instead of a settings switch; ending reward; companions essential outside Hardcore | built 2026-11-30, not played | [G9](#g9) |
| V.A.T.S. slows time instead of pausing; no hip or iron-sight sway (the cone stands for it, [built](fo4_plan_aim_sway.md#built)) | FO4's | left as drift (the user's choice, 2026-10-29) |

### Sound and world

| Gap | Kind | Group |
|---|---|---|
| Explosion sounds are the FO4 stand-in's (119 of 154 FNV explosions have their own) | built 2026-11-30, not played | [G8](#g8) |
| Terminal hum silent (267 terminal bases loop it) (built 2026-11-30, not played) | built | [G14](#g14) |
| Interior ambience: one loop, not four by time of day (17 of 113 acoustic spaces have four); reverb from the nearest vanilla preset (built 2026-11-30, not played) | built | [G14](#g14) |
| Music: no faction-standing, incidental, battle or region music; one stem of three; `PlayMusic` (9 sites) (built 2026-11-30, battle music written 2026-12-31, not played; region music does not exist; `PlayMusic` is [G17](#g17)'s) | built but battle music, which awaits a build | [G14](#g14) |
| Imagespace intro sounds (10 of 215; not built) | not converted | [G14](#g14) |
| Radiation zones snapped to 3 grades (FNV has 59 rate-and-radius pairs); water radiation 2 grades of 5, cells' and worldspaces' own water (all built 2026-11-30, not played) | built; FNV's water colors are not converted | [G15](#g15) |
| Hoover Dam's 7 C4 charges left out | built 2026-11-29, not played | [G1](#g1) |
| FNV HDR imagespace values (target luminance, bloom and sunlight scale) | not converted | a look decision beside [fo4_look.md](fo4_look.md) |
| Room culling off in 29 interiors (944 references) | FO4's | measure frame rate first ([issue plan](done/fo4_issue_plan.md)) |
| `TriggerScreenSplatter` (8 sites, VCG00 burial stages the game never reaches) | not converted | left as drift |

### Scripts and dialogue

The 510 script calls that do nothing (293 scripts, 66 functions; census of
2026-11-29) are mostly inert or notes, not losses: AddAchievement 111,
objective writes 47, ForceTerminalBack 30, Pip-Boy text 21, prose notes 37,
and 46 enable-parent notes the census miscounts as a function `ne`. About
113 were real gaps (the count was not redone after G16 to G18):

| Gap | Kind | Group |
|---|---|---|
| A script waiting for an animation another script started sees it finished: the play record lives in each script's own variables (`anim_playing_falloutnv.py` `played`) | built 2026-11-30, not played | [G16](#g16) |
| Package timers (`SetPackDuration`, 12), `HasBeenEaten`, `IsPlayerGrabbedRef` | built 2026-11-30, not played; nothing marks a corpse eaten yet | [G16](#g16) |
| `GetCurrentAIPackage` (3 sites left; one comes out as `If false`), `PlayMusic` (9), the Stealth Boy spell for `IsSpellTarget` (1), `ResetInventory` (17) | built 2026-11-30, not played | [G17](#g17) |
| `PlayBink` of movies the build doesn't ship (VB01, the FNV logos: 3) | not converted | asset stage |
| `EnterTrigger` on a trigger held in a variable (5), `GetFurnitureMarkerID` (8, 7 in conditions); script `UseWeapon` is built ([G2](#g2)) | not converted | research first |
| xNVSE lambdas (about 10 mod scripts) and `SetEventHandler` (1); Label/Goto appears in none | built 2026-11-30, not played; not in user functions or fragments | [G18](#g18) |
| JIP UI and MCM calls (about 22 mod scripts) | not converted | left as drift |
| The reputation title-change box shows no description: 15 of its 16 strings are FalloutNV.exe defaults the export lacks (`TES4_Reputation.psc` line 60) | built 2026-11-30, not played | [G17](#g17) |
| 14 GenericKids lines on `GetDisposition` | already converting since 2026-11-26, not played | [G17](#g17) |
| Mick's 2 choices: the Pimp-Boy item isn't made | already made since 2026-11-26, not played | [G17](#g17) |
| 61 dialogue lines on `GetIsID` and 11 choices | **dead in FNV too**: all 26 actors tested are never placed or named by a script; the 11 choices name unplaced actors or objectives never authored | left out on purpose |
| Companion barks: 27 lines on poisoned, on fire, used a doctor's bag | doctor's bag built 2026-11-30, not played; FNV's engine never says the other two | [G9](#g9) |
| Companion barks: 16 on regenerating, knocked back, frenzy | knocked back built 2026-11-30, not played; frenzy is never said by FNV's engine; regenerating left | [G11](#g11) |
| Companion barks: 31 on weapon or armor ineffective, 17 on weapon broke | weapon ineffective built 2026-11-30, not played ([G11](#g11)); armor ineffective is never said by FNV's engine, and weapon broke needs companions' guns to wear | left as drift |

### Crafting and Tale of Two Wastelands

| Gap | Kind | Group |
|---|---|---|
| FNV's recipe menu plays in FO4's cooking menu (FO3's workbench has no recipes, so it stays its own scripted message menu): skill needs unseen, no quantity, the player walked to a marker, station scripts dropped, recipes with other conditions skipped | FO4's | [crafting plan route c](fo4_crafting_plan.md#recommendation) |
| Tale of Two Wastelands | not converted | [TTW](fo4_fo3_plan.md#ttw) |

### Built, not played

Most of the rest. Story DLC, courier packs and Fallout 3 past Vault 101;
grass, lights and tone; our own FaceGen; level-ups, tags, Hardcore,
disguises and locks; Caravan and Lucky Horseshoes; Damage Threshold,
weapon poisons, combat styles and projectiles; force greets past two NPCs,
looping and branching scenes, ambient chats; super mutant gun classes.
Play testing is its only closer; the laptop's DLC sweeps start on the DLC
([story tests](fo4_story_tests.md#laptop)).

## <a id="groups"></a>3. Groups that close them

Size is agent-days, estimated. None moves an existing FormID unless marked:
new records hash from authored keys (EditorID, source FormID).

### <a id="g1"></a>G1. Quick fixes (built 2026-11-29, not played; no DLL)

- **Player faction:** built as our own pair of factions instead of a
  copy of PlayerFaction: the attacker joins `F3NV_PlayerFoe`, the player
  `F3NV_PlayerSide`, each the other's Enemy, so no NPC sides with either
  ([fight ends](fo4_pipeline.md#fight-ends)). Fallout 3 puts 16 NPCs in
  PlayerFaction, FNV 2.
- **Hoover Dam's C4:** `spike/mines.py` falls back to the projectile's own
  Default Weapon (`WeapNVC4PlasticExplosive`)
  ([placed mines](fo4_pipeline.md#placed-mines)).
- **Creature combat skill:** the level term applies only with PC Level
  Mult set (45 FNV, 10 FO3 creature bases), so it is set at runtime by an
  ability ([creature skill](fo4_build_next.md#creature-skill)).

### <a id="g2"></a>G2. Package pass (built 2026-11-29, not played; no DLL)

Built: looting Finds ([find-activate](fo4_pipeline.md#find-activate)),
Fisto's two conditions, Cachino's seat
([seat-location](fo4_pipeline.md#seat-location)), Stacey's flee
([flee-via](fo4_pipeline.md#flee-via)), the three flags
([package-flags](fo4_pipeline.md#package-flags)), script `UseWeapon`
([script-use-weapon](fo4_pipeline.md#script-use-weapon)) and package
combat styles ([package-styles](fo4_pipeline.md#package-styles)). Left:
`SetPackDuration` (12 sites) needs a per-actor timer, so it moves to
[G16](#g16)'s keyed store; RL3's two `GetScriptVariable` with no reference
and the Khan messenger's `GetQuestVariable` on quest 0 are authoring
errors, false in FNV too, so they stay left out. Whether FO4's Activate
procedure opens a container or harvests flora for an NPC is unplayed.

The plan was one pass over `spike/packages.py` and `spike/acquire.py`:
- looting Finds as a find-and-take package on containers and flora up to
  FNV's count (whether FO4's Activate procedure loots for an NPC is the
  first check);
- the 4 "never true in this build" conditions, seat targets, flee by way of
  a location;
- package flags on FO4's bits: No Idle Anims as Request Block Idles,
  Pretend In Combat as Weapon Drawn (approximate), No Warn/Attack as
  clearing the aggro-radius interrupt; meanings checked in the CK first;
- script `UseWeapon` as a generated UseWeapon package aimed at the call's
  target; `SetPackDuration` as an end time the package conditions read;
- package combat styles: export PACK `CNAM` and write FO4's.

### <a id="g3"></a>G3. Combat style pass (built 2026-11-30, not played; no DLL)

[A creature's style starts from its stand-in's](fo4_pipeline.md#creature-styles)
(`spike/creature_styles.py`), keyed by (FNV style, stand-in style), so
deathclaws keep Charging. NPC and package styles keep their ids. FNV has no
ranged accuracy field, so FO4's stays.

- **Only `stats` and `fnv` creatures.** `rig` (309 FNV, 27 FO3, 199 in DLC)
  and `speaker` creatures are copies of `EncMolerat01Template` or the
  protectron only as a vehicle, and keep the default body.
- **What the stand-in brings:** deathclaws Charging, throws and the bash
  multipliers (flags 0x1 to 0x38). csDeathclaw, csDogmeatRevised,
  csEyebot and csMolerat clear Dueling, so FNV's converted circle and
  fallback stop acting for them. csRadRoach differs in nothing.
- **Measured 2026-11-30**, the shipped code's hand-over run against the
  built plugins of 2026-11-28/29 and their ledgers. Creature records are
  those found as `FNV_<EditorID>` or its Traits copy, so sized copies are
  not counted. "New" counts a DLC's pair that its master also has, which
  then uses the master's record, so it is an upper bound there:

  | Plugin | Creatures changed | Pairs | Old ids handed over | Old ids unused | New ids |
  |---|---|---|---|---|---|
  | FalloutNV | 356 | 33 | 18 | 0 | 15 |
  | Fallout3 | 289 | 24 | 21 (23 without a fresh export) | 0 | 3 (1) |
  | DeadMoney | 43 | 7 | 2 | 1 | 5 |
  | HonestHearts | 50 | 10 | 9 | 0 | 1 |
  | OldWorldBlues | 131 | 16 | 4 | 0 | 12 |
  | LonesomeRoad | 51 | 7 | 1 | 0 | 6 |
  | Anchorage | 16 | 4 | 0 | 0 | 4 |
  | ThePitt | 12 | 4 | 1 | 0 | 3 |
  | BrokenSteel | 58 | 15 | 0 | 0 | 15 |
  | PointLookout | 21 | 9 | 1 | 0 | 8 |
  | Zeta | 8 | 2 | 0 | 0 | 2 |

  The kept styles keep their ids. The one id that goes unused is Dead
  Money's `NVDLC01HoloRangedCombatStyle`.
- 🛑 **Re-export before building Fallout3.esm.** The work export
  (2026-11-23) has no `CNAM.CombatStyle`, so packages' styles are unseen.
  `CSLibertyPrime` (7 packages) and `CSRoboBrain` (1) would then hand their
  ids to creature pairs, and a later build from a fresh export would move
  them. FalloutNV's and the NV DLCs' package styles overlap no handed-over
  style.

### <a id="g4"></a>G4. Combat overrides (built 2026-11-30, not played; no DLL)

[Findings and code](fo4_pipeline.md#combat-patrol).

- **Use Weapon gets none.** FNV ignores Continue During Combat on it
  (`ShouldUseCombatControllerForPackage`, 0x9078d0; the GECK page says
  "Invalid"), so FNV's 43 flagged Use Weapons were never drift.
- **Patrol, only for Cowardly actors.** An FO4 override Patrol replaces
  fighting, so a fighter's would stop it shooting. Cowards (Confidence 0)
  never fight. Runners: FalloutNV 32 NPCs (the Hoover Dam civilians,
  engineers and crowd troopers) and 1 creature; Fallout3 1 and 1
  (`Sammy`, `CG02Radroach`); Old World Blues 3 creatures; the other DLCs
  none of their own. Fighters' patrols stay drift: 16 NPCs and 8 creatures
  in FalloutNV, 13 and 10 in Fallout3.
- **Creatures get lists.** Creature Guard runners: FalloutNV 19 (8 plain,
  which gain the list; 11 templated, which had it), Fallout3 42 (4 and 38);
  plain ones in Dead Money 3, Old World Blues 5, Lonesome Road 1 and
  Anchorage 3.
- **`DefaultCombatMasterPackage`:** converted NPCs on human bodies never
  carried it; stand-in bodies that do keep it. It only acts on actors
  linked by a `DMP_Combat_*` keyword, which FNV links lack, so it never
  fires. Our own lists now end with it, like vanilla's.
- **FormIDs:** existing override packages and lists keep their ids; Patrol
  copies, lists holding one, and creatures' lists are new.
- **Left as drift:** Travel and Follow. Fallout 4 also picks the first valid
  override in list order, whichever package FNV had current. A Guard's hold
  keeps the package's raw radius, where FNV fights out to
  max(1.5 x radius, 384) (0x980ae0).

### <a id="g5"></a>G5. Navmesh cover (built 2026-11-30, not played; no DLL)

Export FNV's NVCA cover triangles (`fo3fnv_export/record_types/falloutnv.py`),
census FO4's NVNM cover array, write it in `spike/navmesh.py` `pack_nvnm`.
Navmesh ids don't move; `record_convert/navmesh` is not touched, so the shared
navmesh cache is safe.

**Built 2026-11-30, not played** ([navmesh cover](fo4_pipeline.md#navmesh-cover)).
- **Census:** FO4's cover layout read from 7,349 of Fallout4.esm's 7,894
  navmeshes (1,145,167 cover edges, 553,744 mappings) and the Creation
  Kit's own code. FNV's NVCA list is exactly the triangles whose edge flags
  have cover (4,771 FNV and 7,198 FO3 navmeshes), so the converter reads
  the flags and no export is needed.
- **Was wrong, not only missing:** the old build copied FNV's triangle
  flags into FO4's, where those bits mean something else and no cover
  array backed them: 1,894 FNV and 4,507 FO3 navmeshes.
- **Now:** FNV 15,877 cover edges in 1,657 navmeshes (9,836 chains), FO3
  61,018 in 3,913 (40,380). No navmesh id moves.
- **Left:** two bits of vanilla's cover edges (20, 21) are unidentified and
  written 0.

### <a id="g6"></a>G6. Own-rig reactions (built 2026-11-30, not played) and robots (not built, L)

Stagger states in `rig/behavior.Builder` reusing the hit clips (FNV ships
no stagger clips), and FNV's hit, aware and idle sounds as graph sound
events. Robot rigs, later, fill the 7 empty creature markers.

**Built 2026-11-30, not played** ([staggers](fo4_own_rig.md#staggers)).
- 9 of the 13 rigs stagger with a hit clip: gecko, giant rat, spore
  carrier, centaur, giant ant, Think Tank, securitron, cazador and mantis.
  The nightstalker's only hit clip is an 11.67 s loop; the queen ant, raven
  and spore plant have none. One new IDLE per rig, no FormID moved.
- The sounds need nothing: FNV plays Hit, Aware and Idle only where a
  clip's `Enum:` key asks for it, and the graph already raises those
  ([sounds](fo4_own_rig.md#sounds)). Left: the spore plant's Aware, in a
  draw clip no rig plays.
- Robot rigs are not built.

### <a id="g7"></a>G7. Human animation clips (steps 1 and 2 built 2026-11-30, not played; about 12 days left, no DLL but one question)

The [animation plan](fo4_plan_animation.md) phases, one clip pipeline:
1. the 14 guns: a replacement keyword per view, so third person gets its
   own entry (`gun_clips.py` `template_entries`), about 1 day;
2. the clip-map tool (phase 2), about 2 days;
3. melee (phase 5, 4 to 5 days) and unarmed specials (phase 6, 2 to 3
   days): a DLL only if FO4 has no directional power attack (open);
4. weapon-out idles (phase 7, about 2 days, after the ambient idle trees
   are played);
5. super mutants on their own rig with FNV's body, if wanted (6+ days).

**Steps 1 and 2 built 2026-11-30, not played.**
- **Step 1** ([view keywords](fo4_gun_animation.md#view-keywords)): the
  third-person view (2026-11-13) already gave the 14 guns a keyword and an
  entry of their own. But a gun trading two keywords had one swapped per
  copied entry: 8 laser guns lost first person and the Tesla Cannon and
  Missile Launcher Unique third person. All 86 `fnv` guns of FalloutNV.esm
  now match an entry in both views (76 before); FO3's 29 already did.
- **Step 2**: `tools/audit/clip_map.py`
  ([clip map](fo4_plan_animation.md#clip-map)).

### <a id="g8"></a>G8. FNV's own looks in place of stand-ins (built 2026-11-30, not played; no DLL)

As built: [projectile looks](fo4_pipeline.md#projectile-looks) (99 of 147
PROJ copies and 46 of 47 EXPL copies on FNV's model in FNV and FO3, with FNV's
light, Sound 1 and 2 and impact set), [full helmets](fo4_replacements.md#full-helmets)
(43 pieces change path), [ground models](fo4_replacements.md#ground-models)
(52 pieces), [aid items](fo4_replacements.md#engine-items) (8 FormIDs moved,
3 default objects overridden). FO4's beams are stretched to a node named
`BeamEnd`, so FNV's beam meshes work once their end is named that. Needs a full
build: the static converter changed (billboards, sphere emitters, beam and
blast nodes), so meshes reconvert. Left on FO4's: bullet and flamer models,
muzzle flashes, flight sounds.

Planned:
- projectiles, explosions and destruction take FNV's model, light and
  impact (`spike/projectile_copies.py`, `spike/destruction.py`); FO4's
  bullets and lasers are hitscan beams, so beam models need a check;
- armors with no world model get one made from FNV's worn mesh; the 13
  other-slot armors get a path;
- the 10 aid items in `fo4_import/data/replacements.json` drop their
  `"as": "item"` rows (**FormID drift**: ask first; the bobby pin likely
  stays, FO4's lockpicking may need it).

### <a id="g9"></a>G9. Papyrus and records for the character (built 2026-11-30, not played; no DLL)

**Built 2026-11-30, not played.** As planned, except:
- Run 'n Gun divides FNV's moving spread, so it cuts moving's share of
  FO4's cone of fire ([spread](fo4_perks.md#move-spread)), not iron sights; Long
  Haul is FO4's own `FastTravelOverEncumbered`
  ([stat abilities](fo4_perks.md#stat-abilities));
- the unarmed special moves, approximate
  ([moves](fo4_perks.md#unarmed-moves)); Miss
  Fortune is a roll on a V.A.T.S. hit
  ([Miss Fortune](fo4_pipeline.md#miss-fortune));
- 7 total challenges ([totals](fo4_pipeline.md#challenges-totals)): barter,
  stimpak and food health, speech failures (247 lines), items repaired,
  Miss Fortunate Occurrences, doctor's bags;
- barks: used a doctor's bag, with G11's three. Poisoned and on fire are
  lines FNV's engine never says; weapon broke needs companions' guns to
  wear;
- Hardcore: MCM switch, ending notice, companions essential outside it
  ([Hardcore](fo4_hardcore.md#built));
- creature combat skill's level term: already built by [G1](#g1), at run
  time.

Found while measuring: `GetWeaponAnimType` tests hit the type one above
(fixed; Gunslinger, Commando, Super Slam, Unstoppable Force, idles and
lines that test it).

### <a id="g10"></a>G10. Damage Threshold hook, extended (built 2026-11-30, not played; existing DLL)

**Built 2026-11-30, not played**
([bonuses](fo4_pipeline.md#dt-bonuses)): both resistance call stubs pass the
HitData, whose weapon's skill picks one of 5 helper actor values
(`DT<skill>`, 0x840-0x844) added to the target's DT. The plan:

Stonewall and Hit the Deck need the attacker's weapon, which only the hit
has: wrap every resistance call the way the shot one already is
(`fo4_runtime` `damage.cpp`), keep the hit's weapon and explosion, add the
bonus DT. Extends F3NV.dll's existing hook; no new DLL dependency.

### <a id="g11"></a>G11. One hit-event sink (built 2026-11-30, not played; new code in F3NV.dll, approved)

**Built 2026-11-30, not played**
([hit events](fo4_pipeline.md#hit-events), addresses and how each was
checked): 103 of 105 challenges counted (18 damage, 16 hits), the barks
WeaponIneffective, KnockedBack and Crippled, Miss Fortune's trigger. Armor
ineffective is a line FNV's engine never says. The plan:

A `TESHitEvent` sink (damage, limb, flags, aggressor) and a limb-cripple
sink close the damage, body-part, critical, cripple and knockdown
challenges, three companion barks (weapon or armor ineffective, knocked
back) and Miss Fortune's trigger. Shares the hit plumbing with
[G10](#g10). F4SE declares the event but has no dispatcher address for
1.11.240, so it needs an Address Library lookup (unverified).

### <a id="g12"></a>G12. Attack speed (built 2026-11-30, not played; the test below decides the rest)

**Built 2026-11-30, not played** ([attack speed](fo4_perks.md#attack-speed)).
The exe settles most of it: the weapon-speed animation channel
(`ActorWeaponSpeedChannel` -> 0x6CB180, ID 2209006) multiplies
`WeaponSpeedMult` by the weapon's speed for every weapon, so no DLL hook.
The value is the whole multiplier, so the player gets a base of 1.

**The test that decides:** with no speed perk, count the shots of a
semi-automatic and of an automatic gun over 10 seconds of held fire, and 10
melee swings. Then `player.modav weaponspeedmult 1` (value 2) and repeat.
Closed for a kind whose count rises. If only the automatic gun's does not,
its rate comes from the weapon's own fire delay and stays drift; a DLL hook
is needed only if the semi-automatic's does not either.

### <a id="g13"></a>G13. Companion wheel (not built; 3 to 4 days, no DLL)

A Cleanroom UI menu built on its example menu that sets each companion's
own script variables as FNV's wheel does (`Waiting`, `IsFollowingDefault`,
`IsFollowingLong`, `IsFollowingShort`, `CombatStyleRanged`,
`CombatStyleMelee`, `FollowerSwitchAggressive`), plus inventory and
stimpak. Hiring and gear return need only a play test.

### <a id="g14"></a>G14. Audio pass (built 2026-11-30 but battle music and imagespace intro sounds; not played)

Counts are FalloutNV.esm's, from the real records, no build.

| Item | Built | Open |
|---|---|---|
| Explosion sounds | built in [G8](#g8) | by ear |
| Terminal hum | 184 sound markers ([terminal hum](fo4_pipeline.md#terminal-hum)); 44 follow their terminal, 4 its parent | its volume |
| Ambience | 3 interior spaces (of 67) name a compound of their loops ([acoustic spaces](fo4_pipeline.md#acoustic-spaces)); 30 regions give the outdoor spaces their loops and sounds ([exterior spaces](fo4_pipeline.md#exterior-spaces)) | does a running loop re-check its hour, indoors and out |
| Reverb | 10 of our own REVBs for the 10 presets interiors use ([reverb](fo4_pipeline.md#acoustic-reverb)) | by ear |
| Incidental music | 13 regions, day and night, in the cells no zone reaches | is a region sound's chance rolled once a second |
| Region music | nothing to convert: no FNV, FO3 or DLC region has any | |
| Standing music | 6 of the 87 controllers have a list of their own for some reaction, under `GetFactionCombatReaction` ([music](fo4_pipeline.md#music-standing)); 29 play more than one set and now cycle them all | does the reaction follow FNV reputation |
| Stems | 30 controllers' mid and high stems as smaller zones: 292 music regions, ordered by their music types' priorities ([zones](fo4_pipeline.md#music-zones)) | the cut between stems |
| Battle sets | written 2026-12-31, not built: a battle type per controller and region, chosen by `F3NV.dll` ([battle music](fo4_pipeline.md#battle-music)) | by ear |
| `PlayMusic` | built in [G17](#g17), records included | |
| Imagespace intro sounds | not built: IMAD has no sound field. 4 of the 10 are applied by 8 scripts (the `imod` rows), 6 are weather imagespaces | |

FormIDs: none moved. New ids only; 12 media sets' MUSCs are no longer
written (their controllers cycle several sets under a music type of their
own).

Shares `spike/sounds.py`'s descriptor, layer and marker code:
- explosion sounds: FNV's Sound 1 and 2 on each explosion copy
  (`projectile_copies.py` `blast`); one change for destruction,
  projectiles and thrown weapons (0.5 day);
- terminal hum: a sound marker placed with each terminal, enable-parented
  to it (the SNAM field crashed the game) (0.5 to 1 day);
- interior ambience: the four loops as a compound sound under time-of-day
  conditions (whether a running loop re-checks them is the open question);
  reverb as our own REVB per EAX preset (2 days);
- music: incidental sets as region sounds, region music, standing sets as
  tracks conditioned on reputation, battle sets in the zone, mid and high
  stems as smaller zones, `PlayMusic` as `MusicType.Add` (4 days);
- imagespace intro sounds where the modifier is applied.

### <a id="g15"></a>G15. Hazard pass (built 2026-11-30, not played; no DLL)

Built: 59 hazards and 14 spells for FalloutNV.esm's 119 radioactive
references ([radiation](fo4_pipeline.md#radiation)); FNV's six water spells
as drinking and contact spells at their own rads, health and thirst
([water spells](fo4_pipeline.md#water-spells)). Found: vanilla's light
hazard is 10 rads a second, so FNV's commonest source (1) played at ten
times its rate. Cells' and
worldspaces' own water types ([cell water](fo4_pipeline.md#cell-water)):
FNV's 360 clean exterior cells (Lake Mead) no longer take the Commonwealth's
10 rads a second. Left: FNV's water colors, fog, sounds and flow.

Our own hazard per FNV (rate, radius) pair, 59 of them, with an effect at
FNV's rate (`spike/radiation.py`); water drinking and swimming effects
copied per FNV spell at FNV's magnitude (`spike/placeable_water.py`).

### <a id="g16"></a>G16. One keyed store in `F3NV_State` (built 2026-11-30, not played; no DLL)

- **`IsAnimPlaying` across scripts:** an animation one script plays and
  another asks about is kept in `F3NV_State` per reference (the last 128, one
  animation each), not in each script's variables
  (`script_convert/anim_store_falloutnv.py`). FNV shares 1 key over 4
  scripts, FO3 38 over 42; a script asking only about itself keeps its own
  variables. Left: a DLC playing a master's local record stays unread by
  the master's script.
- **`SetPackDuration`** (12 sites): a timer per actor that re-evaluates its
  package at the end.
- **`IsPlayerGrabbedRef`:** `Game.GetPlayerGrabbedRef()`.
- **`HasBeenEaten`, `StartCannibal`:** the store keeps eaten corpses, but
  only `StartCannibal` feeds it. FNV's cannibal perk eats through its perk
  entry "Activate" (entry point 27, 5 perks), converted since 2026-12-08
  (not played) to FO4 entry 14 with the result script as a perk fragment
  ([activate](fo4_perks.md#activate)), so the perk now calls it.
- Not wired to [G9](#g9): its barks read nothing from the store yet.

### <a id="g17"></a>G17. Lists and values from build data (built 2026-11-30, not played; no DLL)

- **`GetCurrentAIPackage`:** `TES4PackageType<n>.HasForm(GetCurrentPackage())`
  on a form list of the build's and its masters' packages of that type
  (`spike/package_types.py`); dialogue and combat codes are actor
  states. Codes only the engine runs (get up and the like) stay
  unconverted, and the `If false` of `VMS38RedLucyBedTriggerScript` is gone.
  An order (`> 6`) asks for none of the types on its other side, or any on
  its own, whichever are fewer. Until [#957](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/957)
  the test was dropped: with YUP, NCR's support people and the hired thugs
  were removed at their way out while fighting or talking.
- **`PlayMusic`:** `MusicType.Add` on a music type made from the record's
  own shipped files, played once (`spike/music.py`): FNV 9 sites, FO3 4,
  the DLCs 33. A record with no file, or one FNV doesn't ship (`1NoMusic`,
  `Endgame01`), plays nothing. MQ05 and MQ11 call it every frame; adding a
  type already playing is unplayed. Dead Money's `NVDLC01EndGameEscape` and
  Fallout 3's `TenpennyLobbyMusic` name a `.wav` the game never shipped (the
  first has an `.mp3` beside it): FNV asks for the file as named
  (`BGSMusicType::InitItem`) and plays nothing when it is missing
  (`PlayAudioMedia` 0x8300c0), so these are silent there too.
- **Stealth Boy:** `IsSpellTarget` of an aid item tests the first effect
  the item converts to (1 site, `VHDKimballSpeechSCRIPT`).
- **`ResetInventory`:** a container refills (`Reset`, at most hourly): 17
  FNV and 3 FO3 sites. An actor keeps its inventory (1 FO3 package): FO4's
  `Reset` on an actor also moves and revives it.
- **Reputation box:** all 16 descriptions, 15 read from FalloutNV.exe
  (`base/exe_settings.py`) and 1 from its game setting.
- **`GetDisposition`, 14 GenericKids lines:** already converting since
  2026-11-26; no change.
- **Pimp-Boy:** already made since 2026-11-26, as armor of the Pip-Boy slot
  on an eyeglasses template; the Pip-Boy on the arm stays FO4's.

### <a id="g18"></a>G18. xNVSE lambdas and event handlers (built 2026-11-30, not played; no DLL)

`script_convert/lambdas_fallout4.py` writes each lambda as a function on
its script: `CallAfterSeconds`, `CallAfterFrames` and `CallWhen` start it on
its own thread. `SetEventHandler` is `RegisterForRemoteEvent` with a
handler that tests the filters, for OnDeath, OnActivate, OnTriggerEnter and
OnTriggerLeave, OnLoad, OnStartCombat, OnActorEquip, OnActorUnequip and
OnAdd. Both games and their DLCs use none of it. In the installed FNV mods'
scripts, 344 lambdas are in block scripts and 212 in user functions;
`SetEventHandler` 24 and 34.

Left as notes: hosts with no instance (user functions, dialogue and package
fragments), events FO4 lacks (cell enter and exit, new game, load game,
JIP's and MCM's), a handler with no reference to listen to, a lambda kept
in a variable, and one that returns a value.

## <a id="left"></a>4. What is left

None of it is played in full. Beyond play testing:

- **Not started:** [G13](#g13) companion wheel; [G7](#g7) steps 4 and 5
  (weapon-out idles, super mutants' own rig; step 3's
  [clips](fo4_combat_feel.md#attack-clips) are built); the
  [crafting menu](fo4_crafting_plan.md#recommendation);
  [TTW](fo4_fo3_plan.md#ttw).
- **Built in part:** battle music and imagespace intro sounds
  ([G14](#g14)); robot rigs and the spore plant's Aware sound ([G6](#g6));
  [G12](#g12)'s automatic-fire test; bullet and flamer models, muzzle
  flashes and flight sounds ([G8](#g8)); Scribe Counter, equip speed,
  disintegration and dismemberment challenges ([G9](#g9), [G11](#g11));
  water colors ([G15](#g15)); the cannibal perk's Activate entry
  and an actor's `ResetInventory` ([G16](#g16), [G17](#g17)); lambdas with
  no instance ([G18](#g18)).
- **Research first:** `EnterTrigger` on a variable,
  `GetFurnitureMarkerID`, two cover-edge bits.
- **Aim and sway:** the cone's width, the varying cone and scoped sway are
  [built](fo4_plan_aim_sway.md#built), not played.

### <a id="order"></a>Order it was planned in


1. [G1](#g1) quick fixes, then the play test of what is built.
2. [G2](#g2) packages and [G3](#g3) combat styles, then a firefight and a
   deathclaw fight, then [G4](#g4).
3. [G14](#g14) audio and [G15](#g15) hazards.
4. [G16](#g16) keyed store and [G17](#g17) build-data lists (the
   `IsAnimPlaying` bug first).
5. [G9](#g9) and [G10](#g10); ask about [G11](#g11); [G12](#g12)'s test.
6. [G7](#g7) step 1 (the 14 guns), [G8](#g8) projectiles and armors.
7. [G13](#g13) companion wheel and the [crafting menu](fo4_crafting_plan.md#recommendation).
8. [G5](#g5) cover, [G6](#g6) reactions, [G18](#g18) lambdas, the rest of
   [G7](#g7).
9. [TTW](fo4_fo3_plan.md#ttw), once it is installed somewhere.

## <a id="asks"></a>5. Asks

Answered: FormID drift ([G8](#g8)'s 8 aid items, [G3](#g3)'s style ids) and
new DLL code ([G11](#g11)) were approved on 2026-11-30. Open:

- Hip and iron-sight sway needs a small hook ([aim and sway](fo4_plan_aim_sway.md#opt-4)).
- A V.A.T.S. pause would reverse the user's 2026-10-29 choice.

## <a id="kept"></a>6. Left as drift

- Robots' corpse poses: FO4's robot skeleton has no ragdoll.
- Avoid Radiation on packages: FO4 has no such flag.
- Travel and Follow kept during combat.
- Combat radius, fire and wait timers, rushing and flee flags: no FO4
  field ([combat styles](fo4_pipeline.md#combat-styles)).
- Equip speed and detection perks; Scribe Counter; the challenges left out.
- Hip and iron-sight sway: FO4 has the sway, off unless an arm is crippled;
  one hook ([option 4](fo4_plan_aim_sway.md#opt-4)). The cone stands for it
  ([built](fo4_plan_aim_sway.md#built)).
- `TriggerScreenSplatter`: only in stages the game never reaches.
- Cinematic contrast average: no FO4 field.
