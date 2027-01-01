// F3NV.dll: FNV's own rules on Fallout 4 (docs/fork/spin_offs.md#move): the weapons' starting condition and no
// combat sprint (plugin.cpp), Damage Threshold (damage.cpp), Hardcore (hardcore.cpp), a Goodbye ending the talk
// (talk.cpp), the natives the casino's movie calls (gfx.cpp), the 3D table behind it (scene3d.cpp), the player's
// scale sizing their collision
// (player_scale.cpp), a picked-up item's owner (pickup.cpp), FO3/FNV's flee rule (flee.cpp), their V.A.T.S.
// cap and cloak term (vats.cpp), a talk cutting the NPC's passing hello (hello.cpp), only the player's assaults
// being crimes (crime.cpp), companions' share of kill XP (kill_xp.cpp), and New Vegas companions hidden while the
// player sneaks and stronger by the player's Charisma (companion.cpp), a converted chem's doses adding up
// towards addiction (addiction.cpp), the player's perk list out of sight during a load (perk_list.cpp), XP for
// disarming a mine (mine_xp.cpp), lockpicking, hacking and pickpocketing by skill (locks.cpp), casino chips and
// Caravan money skipping the Barter skill factor (barter.cpp), and New Vegas's unarmed special moves shown with their
// own animations (unarmed_moves.cpp). The item condition API, the Pip-Boy, the
// transfer menus' CND line and the dialogue menu are Cleanroom UI's (CleanroomUI.dll, CleanroomDialogue.dll).
#pragma once

#include "f4se/GameForms.h"
#include "f4se/GameObjects.h"
#include "f4se/GameReferences.h"
#include "f4se/PapyrusVM.h"
#include "f4se/ScaleformCallbacks.h"
#include "f4se/ScaleformMovie.h"
#include "f4se/ScaleformValue.h"

#include <functional>
#include <initializer_list>
#include <mutex>
#include <string>
#include <vector>

struct ModInfo;
struct F4SESerializationInterface;

namespace condition {

// Guards state the game's threads and Papyrus share (hardcore.cpp's needs).
extern std::mutex g_lock;

// Put `ours` in the function table slot at `slot` when it holds `original`, and log it as `what`; false when it doesn't
// (plugin.cpp).
bool PatchSlot(uintptr_t slot, uintptr_t original, uintptr_t ours, const char *what);

// Record `id` of FalloutHelpers.esl, of type `formType`; null without one. Once data is loaded (names.cpp).
TESForm *HelperForm(UInt32 id, UInt8 formType);

// The EditorID of the first keyword on `list` that is `name`, or with `start` only begins with it; null without one
// (names.cpp).
const char *KeywordNamed(const BGSKeywordForm *list, const char *name, bool start = false);

// ---- Flash helpers (gfx.cpp) ----

// A Flash value as a number (int, uint, number or bool; else 0).
double Num(const GFxValue &v);

// Member `name` of Flash object `obj` into `out`; false when `obj` is not an object or lacks it.
bool Get(GFxValue &obj, const char *name, GFxValue *out);

// Listen for `event` on Flash object `target` with a native `Handler`; false when it could not be added.
template <class Handler>
bool Listen(GFxMovieRoot *movie, GFxValue &target, const char *event) {
    GFxValue args[2];
    movie->CreateString(&args[0], event);
    CreateFunction<Handler>(&args[1], movie);
    return target.Invoke("addEventListener", nullptr, args, 2);
}

// F4SE's Scaleform callback (gfx.cpp): give a movie's f4se.plugins.F3NV the natives the casino's movie calls: Log,
// HudColor, TextureExists (f3ui's Images) and the 3D scene's.
bool RegisterMovieNatives(GFxMovieView *view, GFxValue *plugin);

// ---- A 3D scene behind a menu (scene3d.cpp; docs/fork/fo4_casino_plan.md#phase-3d) ----

// Build and move scenes on the main thread, through F4SE's `taskInterface`; once, when the game has loaded.
void RunScenes(void *taskInterface);

// Show the scene of `text` (the converter's scene text) behind menu `menu`, its lights `brightness` times as bright,
// in place of any other, until the menu closes.
void OpenScene(const char *menu, const char *text, float brightness);

// Play `sequence` of the scene's model named `model` once, after those already asked of it.
void PlayInScene(const char *model, const char *sequence);

enum : SInt32 { kSceneClosed = 0, kSceneShown = 1, kSceneFailed = 2 };

// How the last scene asked for stands; a failed one is logged.
SInt32 SceneState();

// ---- A Goodbye ends the talk (talk.cpp; docs/fork/fo4_pipeline.md#goodbye-ends-talk) ----

// Register F3NV_Talk's native EndTalk, run through F4SE's task interface `tasks`.
void RegisterTalk(VirtualMachine *vm, void *tasks);

// ---- A line a thing says (thing_lines.cpp; docs/fork/fo4_pipeline.md#thing-lines) ----

// Carry a converted line said by a thing to its end, through g_branchTrampoline (set up) and F4SE's task interface
// `tasks`; false when not hooked.
bool HookThingLines(void *tasks);

// Forget the lines under way as a save loads.
void ResetThingLines();

// ---- Damage Threshold (damage.cpp; docs/fork/fo4_pipeline.md#damage-threshold) ----

// Point FO4's two resistance-curve calls at FNV's DT and DR, and count a projectile hit's pellets, through
// g_branchTrampoline (set up); false when not all of them.
bool HookDamage();

// Register F3NV_Damage's natives SetRules, SetBonuses and SetArmorStep.
void RegisterDamage(VirtualMachine *vm);

// ---- A hit (damage.cpp, hits.cpp; docs/fork/fo4_pipeline.md#hit-events) ----

// HitData: the aggressor's and target's handles, the weapon form and its instance, the health damage, the flags and
// the body part hit.
const size_t HIT_AGGRESSOR = 0x40, HIT_TARGET = 0x44, HIT_WEAPON = 0x58, HIT_INSTANCE = 0x60, HIT_VATS = 0x78, HIT_HEALTH = 0x90,
             HIT_FLAGS = 0xC4, HIT_LIMB = 0xD0;

// The field of `hit` at `offset`.
template <class T>
T &HitField(void *hit, size_t offset) {
    return *reinterpret_cast<T *>(static_cast<UInt8 *>(hit) + offset);
}

// The weapon of `hit`; null without one.
TESObjectWEAP *HitWeapon(void *hit);

// KeywordNamed of `weapon`'s keywords, its own or its current mods' (crime.cpp).
const char *WeaponKeyword(const TESObjectWEAP *weapon, const char *name, bool start = false);

// The reference whose handle `hit` has at `handle`, kept by `held`.
TESObjectREFR *HitRef(void *hit, size_t handle, NiPointer<TESObjectREFR> &held);

// Note that a damage of `hit` met its target's Damage Threshold, and whether the minimum-damage floor caught it.
void NoteResisted(void *hit, bool floored);

// Listen for hits and crippled limbs; once, when the game has loaded.
void ListenForHits();

// Hook FO4's limb dismemberment rolls (0xCB5350) so player dismemberments feed F3NV_Hits; false when not all hooked.
bool HookDismember();

// Register F3NV_Hits' native Take.
void RegisterHits(VirtualMachine *vm);

// Whether the call instruction at `site` still calls `target`.
bool CallsTarget(uintptr_t site, uintptr_t target);

// A stub in g_branchTrampoline (set up) running the `size` bytes of `load` (an argument load), then jumping to
// `hook`; 0 when the pool is full.
uintptr_t LoadStub(const UInt8 *load, size_t size, uintptr_t hook);

// ---- FO3/FNV's flee rule (flee.cpp; docs/fork/fo4_combat_feel.md#flee-rule) ----

// Point FO4's flee test, threat updates and hit record at FNV's rule (off until F3NV_Combat.SetFleeRules), through
// g_branchTrampoline (set up); false when not all of them.
bool HookFlee();

// Register F3NV_Combat's natives SetFleeRules and ForceFlee.
void RegisterFlee(VirtualMachine *vm);

// ---- FO3/FNV's V.A.T.S. cap and cloak term (vats.cpp; docs/reference/fallout_vats.md#vats-ours) ----

// Point FO4's V.A.T.S. hit chance and its Mod VATS Hit Chance call at FNV's cap and cloak term (off until
// F3NV_Combat.SetVatsRules), through g_branchTrampoline (set up); false when not both.
bool HookVats();

// Register F3NV_Combat's native SetVatsRules.
void RegisterVats(VirtualMachine *vm);

// ---- A talk cuts the NPC's passing hello (hello.cpp; docs/fork/fo4_pipeline.md#hello-cut) ----

// Let the player's activation talk to an NPC saying a passing hello and suppress passing greetings while the player
// sneaks, through g_branchTrampoline (set up); false when not both.
bool HookHello();

// ---- Why a random chat ends as it begins (chats.cpp; docs/fork/fo4_pipeline.md#chat-refused) ----

// Log each random chat that starts or is refused, with why, through g_branchTrampoline (set up); false when not.
bool TraceChats();

// ---- FO3/FNV visual sneak light & skill term (detection.cpp; issues #58 & #70) ----

// Scale FO4's renderer light into FO3/FNV's 0..100 range and apply FNV's unconditional -0.5 * S visual sneak
// deduction for converted actors (0x6C8770 callers), through g_branchTrampoline (set up); false when not all hooked.
bool HookDetection();

// ---- Converted plugins (converted.cpp) ----

// An actor's crime faction; null without one.
TESForm *CrimeFaction(Actor *actor);

// The plugin `form` comes from when the converter wrote it (its header's author); else null.
ModInfo *ConvertedPlugin(const TESForm *form);

// Those of `forms` that come from converted plugins, in order.
std::vector<TESForm *> ConvertedForms(const tArray<TESForm *> &forms);

// The converted plugin `actor` comes from: its reference's, else (one made in play) its base's, crime faction's or
// race's; else null.
ModInfo *ConvertedActor(Actor *actor);

// Whether `actor` comes from converted FalloutNV.esm or a converted plugin with it as a master.
bool NewVegas(Actor *actor);

// Whether `actor` is a player teammate (SetPlayerTeammate).
bool Teammate(Actor *actor);

// Whether any converted plugin, converted FalloutNV.esm, or converted Fallout3.esm (without FNV) is loaded.
bool HasConvertedPlugin();
bool IsNewVegas();
bool IsFallout3();

// ---- New Vegas companions (companion.cpp; docs/reference/fallout_followers.md#companion-rules) ----

// Let nobody detect a New Vegas companion while the player sneaks and neither is in combat, through
// g_branchTrampoline (set up); false when not.
bool HookCompanionHiding();

// Let a New Vegas companion with FollowerSwitchAggressive set attack enemies hostile to the player (0xC7B3EA ->
// 0xCD0940 inside 0xC7B260), through g_branchTrampoline (set up); false when not.
bool HookCompanionAggressive();

// The factor on the damage, DR and DT of `ref`: 1 + 0.05 x the player's Charisma for a New Vegas companion, else 1.
float CompanionBonus(TESObjectREFR *ref);

// ---- A companion's share of a kill (kill_xp.cpp; docs/reference/fallout_leveling.md#companion-kills) ----

// Count companions' damage to New Vegas victims for kill XP, and pay converted victims' own XP whoever lands the last
// blow, through g_branchTrampoline (set up); false when not both.
bool HookKillXP();

// ---- Only the player assaults (crime.cpp; docs/fork/fo4_pipeline.md#player-crimes) ----

// Make an assault on a converted person no crime unless the player's, through g_branchTrampoline (set up); false when
// not.
bool HookAssault();

// ---- A chem's doses add up (addiction.cpp; docs/reference/fallout_chems_radiation.md#monitor-no-sum) ----

// Add a converted chem's new dose to its running usage monitor, through g_branchTrampoline (set up); false when not.
bool HookAddiction();

// ---- The player's perk list during a load (perk_list.cpp; docs/reference/fallout_chems_radiation.md#perk-list-race) ----

// Keep the player's perk list empty to readers while the game frees or fills it, through g_branchTrampoline (set
// up); false when not both.
bool HookPerkList();

// ---- XP for disarming a mine (mine_xp.cpp; docs/reference/fallout_explosives.md#disarm-xp) ----

// Pay and count the player's disarm of a converted mine by FO3/FNV's rule, through g_branchTrampoline (set up); false
// when not.
bool HookMineXP();

// Register F3NV_Extender's native DetonatePlaced (mine_xp.cpp; docs/fork/fo4_thrown_weapons.md#timers).
void RegisterMines(VirtualMachine *vm);

// ---- A crippled head's Perception (head.cpp; docs/reference/fallout_injury.md#head-perception) ----

// Keep FO4 from taking all of an actor's Perception as the head is crippled; false when its code is not found.
bool HookHead();

// ---- A scripted child fight (child_combat.cpp; docs/fork/fo4_pipeline.md#child-flee) ----

// Let a child F3NV_Combat.KeepFighting marked skip FO4's child flee, through g_branchTrampoline (set up).
bool HookChildCombat();

// Register F3NV_Combat's native KeepFighting.
void RegisterChildCombat(VirtualMachine *vm);

// ---- The player's scale sizes their collision (player_scale.cpp; row d79 of docs/fork/fo4_found_differences.md) ----

// Build the player's character controller at the player's scale while it is not 100%, as FO3 does, through
// g_branchTrampoline (set up); false when not.
bool HookPlayerScale();

// ---- A world item's owner as the player picks it up (pickup.cpp; docs/fork/fo4_pipeline.md#steal-karma) ----

// Note each world item's owner as the player picks it up (PlayerCharacter's PickUpObject slot); false when not.
bool HookPickUp();

// Register F3NV_Factions' native Among.
void RegisterFactions(VirtualMachine *vm);

// Let a condition ask whether a quest failed: GetStageDone at stage 0xFFFF.
bool HookStageDone();

// Keep a converted quest's stages, objectives and marks when it starts again, through g_branchTrampoline (set up);
// false when not (quest_restart.cpp).
bool HookQuestRestart();

// Register F3NV_Extender's native QuestOver.
void RegisterQuestRestart(VirtualMachine *vm);
// Register F3NV_Extender's QuestFailed and FailQuest.
void RegisterQuestFail(VirtualMachine *vm);

// ---- What a poll asks before its body (busy.cpp; docs/reference/fallout_script_timing.md#busy) ----

// Forget the talk's speaker as a save loads or a game starts: the scripts, which keep their own, are asked again.
void ResetBusy();

// TES4Polyfill.InMenuMode: a menu that pauses the game, or one of those FO4 does not count as one.
bool AnyMenuOpen();

// Register F3NV_Busy's natives Now, Talk, Quiet and Live, none of which waits a frame.
void RegisterBusy(VirtualMachine *vm);

// Register F3NV_Theft's native PickedUpOwner.
void RegisterPickUp(VirtualMachine *vm);

// The owner of world reference `ref`: its own, else its cell's; null when neither has one.
TESForm *WorldOwner(TESObjectREFR *ref);

// ---- Lockpicking, hacking and pickpocketing (locks.cpp; docs/reference/fallout_lock_hack_pickpocket.md#ours) ----

// Run the three by FO3/FNV's rules for converted locks, terminals and people (off until F3NV_Locks.SetRules), through
// g_branchTrampoline (set up); false when not all of it.
bool HookLocks();

// Register F3NV_Locks' natives SetRules, Caught and Break, and F3NV_Theft's Wronged.
void RegisterLocks(VirtualMachine *vm);

// ---- Casino chips and Caravan money barter exemption (barter.cpp; docs/reference/fallout_barter.md) ----

// Keep converted CHIP (F3NV_CasinoChip) and CMNY (F3NV_CaravanMoney) items at 1.0x base value in barter, through
// g_branchTrampoline (set up); false when not.
bool HookCurrencyBarter();

// Restock converted vendor factions on FNV's fixed weekdays Sunday (0) and Wednesday (3) (0x2EBB58 -> 0x6470E0),
// through g_branchTrampoline (set up); false when not.
bool HookVendorRestock();

// The converted record named `name` (its EditorID in FO3/FNV) of plugin `asking`, of its masters, then of any loaded one.
TESForm *FormByName(const char *name, const char *asking);

// Register F3NV_Extender's natives SetCellImageSpace, SetCellName, SetZoneRespawns, DispelItem, Reset3DState,
// SetMinimalUse and SetLastExteriorDoor (places.cpp).
void RegisterPlaces(VirtualMachine *vm);

// The co-save callbacks of the image spaces scripts gave cells, through auxvar.cpp's.
void RevertImageSpaces();
void SaveImageSpaces(const F4SESerializationInterface *ser, UInt32 chunk, UInt32 version);
void LoadImageSpaces(const F4SESerializationInterface *ser, UInt32 length);

// Register F3NV_Extender's native SetMerchantChest (barter.cpp).
void RegisterBarter(VirtualMachine *vm);

// The co-save callbacks of the chests scripts gave vendors, through auxvar.cpp's.
void RevertMerchantChests();
void SaveMerchantChests(const F4SESerializationInterface *ser, UInt32 chunk, UInt32 version);
void LoadMerchantChests(const F4SESerializationInterface *ser, UInt32 length);

// ---- Occupied bed sleeper crosshair pick (sleeper.cpp; issue #85) ----

// Redirect crosshair picks on an occupied converted bed (FURN) to its sleeping occupant (0x996DDB -> 0x994570),
// through g_branchTrampoline (set up); false when not.
bool HookSleeperPick();

// ---- What is under the crosshair (crosshair.cpp; docs/fork/nvse_script_language.md#crosshair) ----

// The handle of the reference the game's crosshair picked; 0 for none. Any thread.
UInt32 CrosshairHandle();

// Register F3NV_Extender's natives CrosshairRef, RefInSight and AimPoint.
void RegisterCrosshair(VirtualMachine *vm);

// ---- The loaded cells' references (cell_refs.cpp; docs/fork/nvse_script_language.md#get-refs) ----

// Visit the references of `cell` under its lock until `visit` returns true; whether it did.
bool EachCellRef(TESObjectCELL *cell, const std::function<bool(TESObjectREFR *)> &visit);

// Visit the interior the player is in, else the attached cells of the grid, until `visit` returns true; whether it did.
bool EachLoadedCell(const std::function<bool(TESObjectCELL *)> &visit);

// Visit the live projectiles of the attached cells, in flight or lying as mines, under their manager's lock.
void EachProjectile(const std::function<void(TESObjectREFR *)> &visit);

// Whether `at` is in the interior the player is in, or in an attached cell of the grid.
bool InLoadedCell(const NiPoint3 &at);

// Register F3NV_Extender's natives FormNamed and EditorIDOf (names.cpp).
void RegisterNames(VirtualMachine *vm);

// Register F3NV_Extender's native WaterImmersion (water.cpp).
void RegisterWater(VirtualMachine *vm);

// Register F3NV_Extender's native Ask (checks.cpp).
void RegisterChecks(VirtualMachine *vm);

// Register F3NV_Extender's natives ForceSneak and SneakForced (sneak.cpp).
void RegisterSneak(VirtualMachine *vm);

// Register F3NV_Extender's natives StopSound and IsSoundPlaying (sounds.cpp).
void RegisterSounds(VirtualMachine *vm);

// Register F3NV_Extender's native RefsInArea.
void RegisterCellRefs(VirtualMachine *vm);

// ---- What the player's items weigh (weight.cpp; issues #40 and #923) ----

// Patch PlayerCharacter::AdjustItemWeight (vtable slot 0x256CD00) to apply registered perk item-weight rules; false
// when the slot does not hold 0xC792C0.
bool HookItemWeight();

// The helper actor value TES4InventoryWeight reads as the weight the player carries (docs/fork/fo4_pipeline.md
// #carried-weight): patch the slot of the player's GetActorValue; false when it does not hold 0xCC93D0.
bool HookCarriedWeight();

// Find TES4InventoryWeight; once data is loaded.
void FindCarriedWeight();

// Register F3NV_Combat's natives SetWeightRule and ClearWeightRule.
void RegisterWeight(VirtualMachine *vm);

// Weigh the player's inventory again.
void RefreshPlayerWeight();

// ---- FO3/FNV quest items (quest_items.cpp; docs/fork/fo4_pipeline.md#quest-items) ----

// Whether `form` is an item an inventory holds.
bool IsItem(const TESForm *form);

// Whether `form` is an item flagged as FO3/FNV's quest item: not dropped, sold or stored, and weighing nothing.
bool IsQuestItem(const TESForm *form);

// Point four of the game's quest object tests at that flag too, and keep flagged items when RemoveAllItems clears the
// player's inventory, through g_branchTrampoline (set up); false when not all.
bool HookQuestItems();

// What SetQuestObject changed, in the co-save: undone, saved as record `chunk`, and read back.
void RevertQuestItems();
void SaveQuestItems(const F4SESerializationInterface *ser, UInt32 chunk, UInt32 version);
void LoadQuestItems(const F4SESerializationInterface *ser);

// Register F3NV_Extender's natives IsQuestItem, SetQuestItem and QuestItems.
void RegisterQuestItems(VirtualMachine *vm);

// ---- Combat lines (barks.cpp; issues #71 and #509) ----

// Ask for a converted fighter's Attack line as it fires, through g_branchTrampoline (set up); false when not.
bool HookGunLines();

// Gate FO4's combat Hit barks (0xCD4FC5 -> 0xE8F060) on FO3/FNV's shared 2.0-4.0 s cooldown, through
// g_branchTrampoline (set up); false when not.
bool HookHitBarks();

// ---- Offscreen schedule catch-up on Wait exit (wait_travel.cpp; issue #45) ----

// Move offscreen scheduled converted actors to their active package location on SleepWaitExit (0xD54D81 -> 0xDAA1A0),
// and keep their scheduled package across gaps and dynamic-package interruptions (0xC57AAE, 0xCF494F, 0xCEF8BC),
// through g_branchTrampoline (set up); false when not all hooked.
bool HookWaitTravel();

// Register F3NV_Extender's native ShowSleepWaitMenu.
void RegisterWait(VirtualMachine *vm);

// Clear tracked last-scheduled packages on a save load or new game.
void ResetWaitPackages();

// ---- FO3/FNV compass enemy detection range (compass.cpp; issue #42) ----

// Redirect GetCompassRange (0xDA19F0 -> 0x9D0460) to FNV 3000/1500 (sneak) or FO3 3000/1500 (interior); false if not.
bool HookCompass();

// Register F3NV_Extender's natives CompassHostile and CustomMapMarker (docs/fork/nvse_script_language.md#compass).
void RegisterCompass(VirtualMachine *vm);

// ---- FO3/FNV deep-water holstering and NPC drowning (water.cpp; issue #36) ----

// Holster drawn weapons on swim start (0xC6591E -> 0xCA5F90) and drown submerged converted NPCs at 0 breath
// (0xC65362 -> 0xD00E20); false when not both hooked.
bool HookWater();

// Note what each Papyrus Sound.Play starts (0x1188F39 -> 0x162DD50), for StopSound; false when not hooked.
bool HookSounds();

// Ask `actor` to draw its weapon, or put it away (Actor::DrawWeaponMagicHands; on the game's own thread).
void DrawWeapon(Actor *actor, bool drawn);

// `actor`'s weapon state: 0 away, 1 waiting to draw, 2 drawing, 3 out, 4 waiting to put away, 5 putting away.
UInt32 WeaponState(const Actor *actor);

// ---- FO3/FNV per-actor ACBS No Knockdowns and Not Pushable (knockdown.cpp; issues #54, #929) ----

// Block CanBeKnockedDown (0xC73EC0, 5 callers) for actors whose base carries FNV_NoKnockdowns; false when not all.
bool HookKnockdowns();

// Push whoever is hit back by their own Agility, and not at all one whose base carries FNV_NotPushable
// (docs/reference/fallout_hit_reactions.md#hit-push); false when not hooked.
bool HookHitPush();

// ---- A killing hit's push (kill_push.cpp; docs/reference/fallout_hit_reactions.md#kill-push) ----

// Push a body killed by a weapon with a FNV_KillImpulse_<n> keyword as New Vegas does, through g_branchTrampoline (set
// up); false when not hooked.
bool HookKillPush();

// ---- Unarmed special moves (unarmed_moves.cpp; issue #109) ----

// Hook hkbClipGenerator::activate (vtable 0x263DD38 slot 7 = 0x263DD70, orig 0x14AE9E0) to swap the player's
// unarmed attack clip binding when Legion Assault, Ranger Takedown, Khan Trick or Scribe Counter applies.
bool HookUnarmedMoves();

// Resolve the four FNV unarmed special move perks from FalloutNV.esm once the game loads.
void ResolveUnarmedMoves();

// Record a blocked hit against the player for Scribe Counter's counter-attack window.
void NotePlayerBlockHit();

// ---- Draw, holster and reload speed (equip_speed.cpp; docs/fork/fo4_combat_feel.md#agility-speeds) ----

// The file name at the end of `path`.
const char *FileNameIn(const char *path);

// Play `clip` (animation `path`), starting on the graph of `character`, at its actor's TES4EquipSpeedMult if it is a
// draw or a holster.
void SetEquipSpeed(UInt8 *clip, const char *path, const UInt8 *character);

// Find TES4EquipSpeedMult; once data is loaded.
void FindEquipSpeed(void *taskInterface);

// ---- PipboyStatsMenu::UpdateData save-load null guard (pipboy.cpp; issue #228) ----

// Skip PipboyStatsMenu::UpdateData (vtable slot 0x253DB18) while PipboyDataManager's statsData map is empty during
// a save load; false when the slot does not hold 0xAEC240.
bool HookPipboyStats();

// ---- FNV Hardcore (hardcore.cpp; docs/fork/fo4_hardcore.md#dll) ----

// INI color `prefix`R/G/B:Interface (the player's HUD colors, e.g. iHUDColor) as 0xRRGGBB; white when not found.
UInt32 HudColor(const char *prefix);

// Weigh ammo while Hardcore is on: FO4's ammo weight test, through g_branchTrampoline (set up); false when not.
bool HookAmmoWeight();

// Listen for menus opening, with F4SE's task interface, and give the open HUD its needs fields on the UI thread as
// each opens (so a HUD opened before the listener still gets them); once the game has loaded.
void InstallHud(void *taskInterface);

// Register F3NV_Hardcore's native Track.
void RegisterHardcore(VirtualMachine *vm);

// ---- Run archive (runlog.cpp; docs/fork/fo4_condition.md#run-archive) ----

// While the Trace mod is on: the previous run's logs copied into its run folder and this run's folder opened with
// the Data files it loads; what was done, for the log ('' when the Trace mod is off). Before F3NV.log reopens.
std::string ArchiveRun();

// ---- FOSE/xNVSE/JIP LN runtime natives (extender.cpp; docs/fork/nvse_script_language.md) ----

// Clear per-script GetGameLoaded / NewGame state on a save load or new game, and all start-up state in a save whose scripts
// never started up (docs/fork/nvse_script_language.md#started-saves).
void OnExtenderGameLoaded(bool isNewGame);

// The scripts that did their start-up work in this playthrough, kept in the co-save through auxvar.cpp.
void RevertStarted();
void SaveStarted(const F4SESerializationInterface *ser, UInt32 chunk, UInt32 version);
void LoadStarted(const F4SESerializationInterface *ser, UInt32 length);

// Let scripts call these F3NV_Extender natives without waiting a frame (F4SE's NoWait flag). Each must be safe on any
// thread: it reads or stores single values, or holds a lock (docs/fork/nvse_script_language.md#no-wait).
void AnyThread(VirtualMachine *vm, std::initializer_list<const char *> natives);

// Register F3NV_Extender's natives (GameRestarted, GameLoaded, FileExists, Get/SetINIFloat, Get/SetINIString).
void RegisterExtender(VirtualMachine *vm);

// Register F3NV_Extender's trait, list, math and form natives (extender_traits.cpp).
void RegisterExtenderTraits(VirtualMachine *vm);

// Register F3NV_Extender's INI section, directory, JSON and custom event natives (extender_io.cpp).
void RegisterExtenderIO(VirtualMachine *vm);

// xNVSE GetType: the FNV type code of `form`, or of a reference's base; 0 when FNV has no such type (extender_io.cpp).
SInt32 FnvFormType(TESForm *form);

// xNVSE's filter test: `filterId`, 0 for any, is `form`, that reference's base, or a list with either (events.cpp).
bool PassesFilter(UInt32 filterId, TESForm *form);

// Join the game's events xNVSE handlers may listen to (events.cpp); once, when the game has loaded.
void ListenForEngineEvents();

// Send OnCrosshairOff and OnCrosshairOn when the crosshair's reference has changed since the last call, on the game's
// thread; none while `loading` (events.cpp).
void NoteCrosshair(bool loading);

// Send OnFastTravel with the reference the player will land at, on the game's thread (events.cpp).
void NoteFastTravel(TESObjectREFR *landing);

// Send actor value changes to the scripts listening for them (events.cpp; nvse_script_language.md#actor-value-events).
bool HookStatChange();

// Poll the keys, controls and gamepad buttons scripts listen to and run their main loop callbacks, with F4SE's task
// interface (input.cpp; docs/fork/nvse_script_language.md#input); once, when the game has loaded.
void ListenForKeys(void *taskInterface);

// End the callbacks that last until a load, and let the others start again: the load drops the scripts they ran.
void ResetLoops();

// Let scripts keep keys from the game and press them (input.cpp; docs/fork/nvse_script_language.md#switched-keys).
bool HookButtons();

// Register F3NV_Extender's natives of keys, controls, the gamepad and the main loop.
void RegisterInput(VirtualMachine *vm);

// The virtual key of FO4's Wait, T when it is not bound (wait_travel.cpp).
UInt32 MappedWaitKey();

// Register F3NV_Extender's natives ListenForEvent, StopListening, MenuReference and SoldCount (events.cpp).
void RegisterEngineEvents(VirtualMachine *vm);

// Ask ShowOff's OnPreActivate handlers before each activation they want (activation.cpp;
// docs/fork/nvse_script_language.md#before-activation), through g_branchTrampoline (set up) and F4SE's task interface;
// false when not.
bool HookActivation(void *taskInterface);

// Drop the activations still being asked about: a load drops the scripts asked.
void ResetActivations();

// Register F3NV_Extender's natives ListenForActivation and ActivationAnswered.
void RegisterActivation(VirtualMachine *vm);

// Register F3NV_Extender's natives ButtonBox and FormatText (message_box.cpp).
void RegisterMessageBox(VirtualMachine *vm);

// Answer a form's description from SetFormDescription's and SetMessageDisabled's texts first (texts.cpp), through
// g_branchTrampoline (set up); false when not.
bool HookDescriptions();

// Register F3NV_Extender's natives SetFormDescription, Get/SetMessageDisabled and SetObjectiveText (texts.cpp).
void RegisterTexts(VirtualMachine *vm);

// Shared INI helpers (extender_io.cpp): Data\MCM\Settings\<file> overlays Data\Config\<file>.
bool ReadIniMerged(const char *setting, const char *file, const char *plugin, std::string &out);
bool ParseIniFloat(const std::string &raw, float &out);
bool WriteIniSynced(const char *setting, const char *value, const char *file, const char *plugin);

// ---- JIP LN AuxiliaryVariable and RefMap storage (auxvar.cpp; docs/fork/research/nvse_port.md#aux-storage) ----

// Register F4SE co-save callbacks (JPAV, JPRM) and form-delete cleanup for persistent AuxVars and RefMaps.
void InitAuxVarSerialization(void *serialization, UInt32 handle);

// Drop the temporary ('*') AuxVars and RefMaps and the assigned keywords, which otherwise last until the game closes.
void ForgetTemporaries();

// Register F3NV_Extender's AuxVar* and RefMap* natives.
void RegisterAuxVars(VirtualMachine *vm);

// ---- Object-LOD ToggleRefID resolution and Opposite-of-Parent support (lod_toggle.cpp; issue #111) ----

// Redirect FO4's two ToggleRefID GetFormByID calls (0x7C3339, 0x7C3C70 -> 0x311B80) through g_branchTrampoline;
// false when not both hooked.
bool HookLodToggles();

// Load Data\LODSettings\F3NV_lod_toggles.json against the active load order and mark parents 0x100.
void LoadLodToggles();

// Re-apply flag 0x100 (LOD Respects Enable State) on resolved toggle parents after a save load or new game.
void ApplyLodToggleFlags();

// ---- The Pip-Boy light as a global (pipboy_light.cpp; docs/fork/fo4_pipeline.md#pipboy-light) ----

// Find the helper plugin's TES4PipBoyLight and set it each frame through F4SE's `taskInterface`; once data is loaded.
void WatchPipboyLight(void *taskInterface);

// ---- Battle music by place (music.cpp; docs/fork/fo4_pipeline.md#battle-music) ----

// Start a fight's music by the place around it, through g_branchTrampoline (set up); false when not.
bool HookBattleMusic();

// Read the converted plugins' lists of battle music and the places it plays over; once data is loaded.
void ReadBattleMusic();

// ---- Arrays inside arrays (arrays.cpp; docs/fork/nvse_script_language.md#nested-arrays) ----

// Register F3NV_Arrays' natives (ArrayOf, VarOf).
void RegisterArrays(VirtualMachine *vm);

}  // namespace condition
