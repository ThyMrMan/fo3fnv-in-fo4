// F3NV: FNV's own rules on Fallout 4 (condition.h; docs/fork/spin_offs.md#move): weapons' starting condition and
// no combat sprint (here), Damage Threshold, Hardcore, a Goodbye ending the talk, and the casino movie's natives.
// The item condition API and the Pip-Boy are Cleanroom UI's CleanroomUI.dll, which this plugin no longer carries.
// Built against F4SE 0.7.9 for Fallout4.exe 1.11.240.
#include "condition.h"

#include "f4se/PluginAPI.h"
#include "f4se/GameReferences.h"
#include "f4se/GameSettings.h"
#include "f4se/PapyrusVM.h"
#include "f4se_common/BranchTrampoline.h"
#include "f4se_common/SafeWrite.h"
#include "f4se_common/f4se_version.h"

#include <shlobj.h>

namespace condition {

std::mutex g_lock;

bool PatchSlot(uintptr_t slot, uintptr_t original, uintptr_t ours, const char *what) {
    bool found = *reinterpret_cast<uintptr_t *>(slot) == original;
    if (found) SafeWrite64(slot, ours);
    _MESSAGE("%s %s", what, found ? "hooked" : "not hooked (slot not found)");
    return found;
}

}  // namespace condition

namespace {

using namespace condition;

PluginHandle g_handle = kPluginHandle_Invalid;
void *g_tasks = nullptr;

// ---- Starting condition (docs/fork/fo4_condition.md#entry-condition) ----
// The game gives an item spawned from an inventory entry the entry's COED condition (0x271570) only when the
// item has a maximum health (0x316940: armor's own field, ammo's charge, else a health component). Weapons have
// none, so their COED was dropped. The one call there (0x271611) is redirected: a weapon answers 1, so its
// condition applies. Vanilla puts COED only on power armor entries, so only FNV's data is affected.
using MaxHealthFn = UInt32 (*)(TESForm *, TESObjectREFR *);
RelocAddr<MaxHealthFn> MaxHealth(0x316940);
RelocAddr<uintptr_t> SPAWN_HEALTH_CALL(0x271611);
// The spawn-health call, damage.cpp's four calls and two stubs, hardcore.cpp's call, child_combat.cpp's call,
// player_scale.cpp's call, flee.cpp's five calls and stub, vats.cpp's five calls and stub, hello.cpp's two calls,
// crime.cpp's call, kill_xp.cpp's two calls and stubs, companion.cpp's call, addiction.cpp's call and stub,
// perk_list.cpp's two calls, mine_xp.cpp's call, locks.cpp's eleven calls and branch, barter.cpp's call and stub,
// barks.cpp's four calls, wait_travel.cpp's five calls, companion.cpp's aggressive call and stub, barter.cpp's restock call,
// sleeper.cpp's pick call, hits.cpp's four dismemberment calls, damage.cpp's explosion limb & FO3 crit calls,
// hello.cpp's sneak greeting call, detection.cpp's four score calls, lod_toggle.cpp's two lookup calls,
// compass.cpp's call, water.cpp's two calls and stub, knockdown.cpp's five calls, texts.cpp's branch and stub,
// quest_items.cpp's five calls, thing_lines.cpp's two jumps, activation.cpp's branch and stub, chats.cpp's three
// calls, music.cpp's three calls and stub, tumble.cpp's call:
// ~76 calls and thirteen stubs.
const size_t TRAMPOLINE_SIZE = 4096;

UInt32 SpawnMaxHealth(TESForm *form, TESObjectREFR *ref) {
    UInt32 health = MaxHealth(form, ref);
    return health || !form || form->formType != kFormType_WEAP ? health : 1;
}

// Redirect the spawn routine's max-health call to SpawnMaxHealth, with F4SE's branch pool; false when it cannot.
bool HookSpawnHealth(const F4SEInterface *f4se) {
    auto *trampolines = static_cast<F4SETrampolineInterface *>(f4se->QueryInterface(kInterface_Trampoline));
    void *pool = trampolines ? trampolines->AllocateFromBranchPool(g_handle, TRAMPOLINE_SIZE) : nullptr;
    if (!pool) return false;
    g_branchTrampoline.SetBase(TRAMPOLINE_SIZE, pool);
    return g_branchTrampoline.Write5Call(SPAWN_HEALTH_CALL.GetUIntPtr(), uintptr_t(SpawnMaxHealth));
}

// ---- No combat sprint (docs/fork/fo4_pipeline.md#combat-sprint) ----
// FO3/FNV actors never sprint; FO4's approach controller (0x1008c20) sprints at a far target while the INI setting
// bCombatPathSprinting:Combat (its Setting at 0x2F38A98, read at 0x1008f12) is on. Turned off for every actor, as
// FNV plays; set at load and again once the game has loaded, after the INI files are read.
RelocAddr<Setting *> COMBAT_PATH_SPRINTING(0x2F38A98);
const char *SPRINT_SETTING = "bCombatPathSprinting:Combat";

void NoCombatSprint() {
    auto *setting = reinterpret_cast<Setting *>(COMBAT_PATH_SPRINTING.GetUIntPtr());
    bool found = setting->name && !strcmp(setting->name, SPRINT_SETTING);
    if (found) setting->data.u8 = 0;
    _MESSAGE("combat approach sprint %s", found ? "off" : "left on (setting not found)");
}

// F4SE messages: once the game has loaded (the INI files are read and the UI exists), no combat sprint again, and
// listen for menus for the Hardcore HUD and for hits; reset GetGameLoaded state on each save load or new game.
void OnMessage(F4SEMessagingInterface::Message *msg) {
    if (msg->type == F4SEMessagingInterface::kMessage_PreLoadGame) {
        ResetWaitPackages();
        ResetThingLines();
        ResetBusy();
        ResetLoops();
        ResetActivations();
        return;
    }
    if (msg->type == F4SEMessagingInterface::kMessage_NewGame ||
        (msg->type == F4SEMessagingInterface::kMessage_PostLoadGame && msg->data)) {
        if (msg->type == F4SEMessagingInterface::kMessage_NewGame) ResetWaitPackages(), ResetLoops();
        ResetBusy();
        ApplyLodToggleFlags();
        OnExtenderGameLoaded(msg->type == F4SEMessagingInterface::kMessage_NewGame);
        RefreshPlayerWeight();
        return;
    }
    if (msg->type != F4SEMessagingInterface::kMessage_GameLoaded) return;
    NoCombatSprint();
    LoadLodToggles();
    InstallHud(g_tasks);
    ListenForHits();
    ListenForEngineEvents();
    ListenForKeys(g_tasks);
    ResolveUnarmedMoves();
    ReadBattleMusic();
    WatchPipboyLight(g_tasks);
    FindCarriedWeight();
    FindEquipSpeed(g_tasks);
}

bool Register(VirtualMachine *vm) {
    RegisterTalk(vm, g_tasks);
    RegisterDamage(vm);
    RegisterHits(vm);
    RegisterHardcore(vm);
    RegisterChildCombat(vm);
    RegisterFlee(vm);
    RegisterVats(vm);
    RegisterPickUp(vm);
    RegisterFactions(vm);
    RegisterQuestFail(vm);
    RegisterQuestRestart(vm);
    RegisterBusy(vm);
    RegisterLocks(vm);
    RegisterWeight(vm);
    RegisterExtender(vm);
    RegisterExtenderTraits(vm);
    RegisterExtenderIO(vm);
    RegisterEngineEvents(vm);
    RegisterInput(vm);
    RegisterActivation(vm);
    RegisterMessageBox(vm);
    RegisterCrosshair(vm);
    RegisterCellRefs(vm);
    RegisterCompass(vm);
    RegisterTexts(vm);
    RegisterQuestItems(vm);
    RegisterAuxVars(vm);
    RegisterArrays(vm);
    RegisterNames(vm);
    RegisterWater(vm);
    RegisterChecks(vm);
    RegisterSneak(vm);
    RegisterMines(vm);
    RegisterBarter(vm);
    RegisterPlaces(vm);
    RegisterWait(vm, g_tasks);
    RegisterSounds(vm);
    _MESSAGE("registered F3NV's natives");
    return true;
}

}  // namespace

extern "C" {

__declspec(dllexport) F4SEPluginVersionData F4SEPlugin_Version = {
    F4SEPluginVersionData::kVersion,
    21,
    "F3NV",
    "fo3fnv-in-fo4",
    0,
    0,
    {RUNTIME_VERSION_1_11_240, 0},
    0,
};

__declspec(dllexport) bool F4SEPlugin_Load(const F4SEInterface *f4se) {
    std::string run = ArchiveRun();
    gLog.OpenRelative(CSIDL_MYDOCUMENTS, "\\My Games\\Fallout4\\F4SE\\F3NV.log");
    if (!run.empty()) _MESSAGE("run archive: %s", run.c_str());
    g_handle = f4se->GetPluginHandle();
    auto *papyrus = static_cast<F4SEPapyrusInterface *>(f4se->QueryInterface(kInterface_Papyrus));
    if (!papyrus) {
        _MESSAGE("no Papyrus interface");
        return false;
    }
    _MESSAGE("F3NV loaded, runtime %08X", f4se->runtimeVersion);
    g_tasks = f4se->QueryInterface(kInterface_Task);
    auto *messaging = static_cast<F4SEMessagingInterface *>(f4se->QueryInterface(kInterface_Messaging));
    InitAuxVarSerialization(f4se->QueryInterface(kInterface_Serialization), g_handle);
    bool trampoline = HookSpawnHealth(f4se);
    _MESSAGE("weapon starting condition %s", trampoline ? "hooked" : "not hooked");
    if (trampoline) {
        HookDamage(), HookAmmoWeight(), HookChildCombat(), HookPlayerScale(), HookFlee(), HookVats(), HookHello();
        HookAssault(), HookKillXP(), HookCompanionHiding(), HookCompanionAggressive(), HookAddiction(), HookPerkList();
        HookMineXP(), HookLocks(), HookCurrencyBarter(), HookVendorRestock(), HookHitBarks(), HookWaitTravel();
        HookGunLines(), HookQuestRestart();
        HookSleeperPick(), HookDismember(), HookDetection(), HookLodToggles();
        HookCompass(), HookWater(), HookKnockdowns(), HookDescriptions(), HookQuestItems(), HookStatChange();
        HookThingLines(g_tasks), HookActivation(g_tasks), HookSounds(), HookButtons(), TraceChats();
        HookBattleMusic(), HookKillPush(), HookHitPush(), HookTumble();
    }
    auto *scaleform = static_cast<F4SEScaleformInterface *>(f4se->QueryInterface(kInterface_Scaleform));
    if (!scaleform || !scaleform->Register("F3NV", RegisterMovieNatives)) _MESSAGE("no movie natives");
    HookPickUp();
    HookHead();
    HookPipboyStats();
    HookItemWeight();
    HookCarriedWeight();
    HookUnarmedMoves();
    HookStageDone();
    NoCombatSprint();
    if (!messaging || !g_tasks || !messaging->RegisterListener(g_handle, "F4SE", OnMessage))
        _MESSAGE("no Hardcore HUD (messaging %p, task %p)", messaging, g_tasks);
    return papyrus->Register(Register);
}

}
