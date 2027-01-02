// F3NV: offscreen scheduled actor catch-up on Sleep/Wait exit (issue #45, D44) and keeping the last scheduled package
// across schedule gaps and dynamic-package interruptions (issue #57, D56).
//
// Fallout4.exe 1.11.240. During Wait (0xD5D4F0), low-process actors tick once per game hour, and SleepWaitExit
// (0xD54D60) calls ProcessLists package evaluation (0xDAA1A0 at 0xD54D81) and high-process update (0xDA8620 at
// 0xD54D8D) without calling Actor::MoveToPackageLocation (0xC729E0) for offscreen actors. FO3/FNV teleports offscreen
// actors to their scheduled Eat/Sleep/Travel package location when Wait ends. Hooking 0xD54D81 snapshots offscreen
// converted actors (middleHigh/middleLow/low lists, no loaded 3D, not in the player's cell, alive, enabled, not in
// combat, not a teammate) whose active package has a schedule (PACK_SCHED_DATA.duration > 0) and is currently valid,
// and calls 0xC729E0(actor, 0, nullptr) after 0xDAA1A0 finishes and before 0xDA8620 runs.
//
// In FO3/FNV (packagelist.cpp:158), an actor whose package list has no valid entry keeps its running package. In FO4,
// Actor::FindBestPackage (0xC57A20) queries the Default Package List (0x65DBD0 at 0xC57AAE) before keeping
// currentPackage, and temporary dynamic FFxxxxxx packages (dialogue/trespass/flee) or 0xCEF8BC's ClearActorPackage
// replace currentPackage so DPLT's GetIsCurrentPackage==0 fallback overwrites the scheduled package. Hooking 0xC57AAE
// returns the actor's running or last-picked scheduled package before DPLT runs.
//
// 0xD58330 fast travels the player to its second argument; its one call (0xD56D2D) tells the scripts first, where
// JIP LN's SetOnFastTravelEventHandler does (0x93BF22 in FNV; docs/fork/nvse_script_language.md#engine-events).
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/GameInput.h"
#include "f4se/GameMenus.h"
#include "f4se/GameReferences.h"
#include "f4se/PapyrusArgs.h"
#include "f4se/PapyrusNativeFunctions.h"
#include "f4se/PluginAPI.h"
#include "f4se/GameThreads.h"
#include "f4se_common/BranchTrampoline.h"

#include <mutex>
#include <unordered_map>
#include <vector>
#include <windows.h>

namespace condition {

namespace {

using WaitEvalFn = void (*)(void *);
using PassHoursFn = void (*)(Actor *, SInt32, bool);
using HealFn = void (*)(Actor *);
using MoveToPkgFn = void (*)(Actor *, UInt8, void *);
using ClearPkgFn = void (*)(void *, Actor *);
using SetPkgFn = void (*)(void *, TESForm *, Actor *);
using PickDpltFn = TESForm *(*)(void *, Actor *, void *);
using PkgValidFn = UInt32 (*)(void *, Actor *);
using ActorTestFn = bool (*)(void *, UInt32, Actor *);
using IsDeadFn = bool (*)(Actor *, bool);
using Get3DFn = void *(*)(TESObjectREFR *);
using UpdateGameTimeFn = void (*)(Actor *, float);
using FastTravelFn = void (*)(Actor *, TESObjectREFR *, void *);
using AVSingletonFn = void *(*)();
using OpenSleepWaitFn = void (*)(UInt32 *, UInt8);
using DispatchQueueFn = void (*)(void *, void *);

const char *EXTENDER_SCRIPT = "F3NV_Extender";

RelocAddr<WaitEvalFn> EvaluateWaitPackages(0xDAA1A0);
RelocAddr<MoveToPkgFn> MoveToPackageLocation(0xC729E0);
RelocAddr<ClearPkgFn> ClearActorPackage(0xCE9C00);
RelocAddr<SetPkgFn> SetCurrentPackage(0xCF1650);
RelocAddr<PickDpltFn> PickDefaultPackageList(0x65DBD0);
RelocAddr<PkgValidFn> IsPackageValid(0x75E770);
RelocAddr<ActorTestFn> IsActorInCombat(0x1107A60);
RelocAddr<UpdateGameTimeFn> UpdateGameTime(0xCE1C40);
RelocAddr<FastTravelFn> FastTravel(0xD58330);
RelocAddr<AVSingletonFn> GetAVSingleton(0x263440);
RelocAddr<OpenSleepWaitFn> OpenSleepWaitMenu(0x107CC60);
RelocAddr<DispatchQueueFn> DispatchInputQueue(0x1673AE0);
// The wait menu's loop without the menu (third argument: autosave), and what a bed heals the player with.
RelocAddr<PassHoursFn> PassGameHours(0xD54EE0);
RelocAddr<HealFn> ResetHealthAndLimbs(0xC63870);
RelocPtr<void *> g_calendar(0x30E8B28);
RelocPtr<UInt32> g_invalidRefHandle(0x30E5280);
RelocAddr<uintptr_t> WAIT_EVAL_CALL(0xD54D81);
RelocAddr<uintptr_t> MOVE_CLEAR_PKG_CALL(0xCEF8BC);
RelocAddr<uintptr_t> PICK_DPLT_CALL(0xC57AAE);
RelocAddr<uintptr_t> PICK_SET_PKG_CALL(0xCF494F);
RelocAddr<uintptr_t> FAST_TRAVEL_TIME_CALL(0xD585BA);
RelocAddr<uintptr_t> FAST_TRAVEL_CALL(0xD56D2D);
RelocAddr<uintptr_t> PLAYER_INPUT_DISPATCH_CALL(0xC34EE7);

const UInt32 AV_ENDURANCE = 0x2C4, AV_HEAL_RATE = 0x2D7, DEFAULT_WAIT_VK = 0x54;
const size_t AV_HEALTH_AT = 0xD8, RESTORE_AV_SLOT = 0x40 / sizeof(void *);

std::mutex g_pkgLock;
std::unordered_map<UInt32, UInt32> g_lastScheduled;
thread_local TESForm *t_dpltResult = nullptr;

// ProcessLists actor handle arrays at +0xA0 (high), +0xA8 (midHigh), +0xB0 (midLow), +0xB8 (low).
// Each entry points to { UInt32 *data; UInt32 cap; UInt32 pad; UInt32 count; } (count at +0x10).
const size_t LISTS_OFFSET = 0xA0;
const size_t ACTOR_PROCESS = 0x300, PROCESS_PACKAGE = 0x20, PACKAGE_DURATION = 0x58;
const size_t IS_DEAD_SLOT = 0x600 / sizeof(void *), GET_3D_SLOT = 0x460 / sizeof(void *);
const UInt32 FLAG_SKIP = 0x00000820;  // Disabled (0x800) | Deleted (0x20).

struct HandleArray {
    UInt32 *data;
    UInt32 capacity;
    UInt32 pad;
    UInt32 count;
};

bool IsDead(Actor *actor) {
    return (*reinterpret_cast<IsDeadFn **>(actor))[IS_DEAD_SLOT](actor, false);
}

void *Get3D(TESObjectREFR *ref) {
    return (*reinterpret_cast<Get3DFn **>(ref))[GET_3D_SLOT](ref);
}

bool ShouldCatchUp(Actor *actor, PlayerCharacter *player) {
    if (!actor || actor == player || actor->formType != kFormType_ACHR) return false;
    if (actor->flags & FLAG_SKIP) return false;
    if (actor->parentCell && actor->parentCell == player->parentCell) return false;
    if (Get3D(actor) != nullptr) return false;
    if (IsDead(actor) || Teammate(actor) || IsActorInCombat(nullptr, 0, actor)) return false;
    if (!ConvertedActor(actor)) return false;
    auto *proc = *reinterpret_cast<UInt8 **>(reinterpret_cast<UInt8 *>(actor) + ACTOR_PROCESS);
    if (!proc) return false;
    auto *pkg = *reinterpret_cast<UInt8 **>(proc + PROCESS_PACKAGE);
    if (!pkg) return false;
    // Skip expired packages kept between scheduled slots (D56 / #57): calling MoveToPackageLocation(actor, 0, nullptr)
    // on an interior actor whose kept package is outside its PSDT window invokes 0xCEF150 -> 0xCE9C00, clearing
    // currentPackage to NULL so the fallback DPLT package overwrites it.
    return *reinterpret_cast<SInt32 *>(pkg + PACKAGE_DURATION) > 0 && IsPackageValid(pkg, actor) != 0;
}

bool IsScheduledStatic(TESForm *pkg) {
    return pkg && (pkg->formID >> 24) != 0xFF &&
           *reinterpret_cast<SInt32 *>(reinterpret_cast<UInt8 *>(pkg) + PACKAGE_DURATION) > 0;
}

void PreservePackageAfterMove(void *actorPkg, Actor *actor) {
    if (actor && ConvertedActor(actor)) {
        auto *pkg = *reinterpret_cast<TESForm **>(static_cast<UInt8 *>(actorPkg) + 8);
        if (IsScheduledStatic(pkg)) return;
    }
    ClearActorPackage(actorPkg, actor);
}

TESForm *PickFallbackOrKeep(void *npcBase, Actor *actor, void *dplt) {
    t_dpltResult = nullptr;
    if (actor && ConvertedActor(actor)) {
        auto *proc = *reinterpret_cast<UInt8 **>(reinterpret_cast<UInt8 *>(actor) + ACTOR_PROCESS);
        auto *cur = proc ? *reinterpret_cast<TESForm **>(proc + PROCESS_PACKAGE) : nullptr;
        if (IsScheduledStatic(cur)) return cur;
        UInt32 savedId = 0;
        {
            std::lock_guard<std::mutex> hold(g_pkgLock);
            auto it = g_lastScheduled.find(actor->formID);
            if (it != g_lastScheduled.end()) savedId = it->second;
        }
        if (savedId) {
            TESForm *saved = LookupFormByID(savedId);
            if (saved && saved->formType == kFormType_PACK && IsScheduledStatic(saved)) return saved;
        }
    }
    TESForm *res = PickDefaultPackageList(npcBase, actor, dplt);
    t_dpltResult = res;
    return res;
}

void TrackPickedPackage(void *proc, TESForm *newPkg, Actor *actor) {
    SetCurrentPackage(proc, newPkg, actor);
    TESForm *dplt = t_dpltResult;
    t_dpltResult = nullptr;
    if (!actor || !ConvertedActor(actor)) return;
    if (newPkg && (newPkg->formID >> 24) != 0xFF) {
        std::lock_guard<std::mutex> hold(g_pkgLock);
        if (IsScheduledStatic(newPkg))
            g_lastScheduled[actor->formID] = newPkg->formID;
        else if (newPkg != dplt)
            g_lastScheduled.erase(actor->formID);
    }
}

void CatchUpOnWait(void *processLists) {
    EvaluateWaitPackages(processLists);
    auto *player = *g_player;
    if (!processLists || !player) return;

    // Snapshot matching offscreen handles first because MoveToPackageLocation can move actors between lists.
    std::vector<UInt32> handles;
    auto **lists = reinterpret_cast<HandleArray **>(static_cast<UInt8 *>(processLists) + LISTS_OFFSET);
    for (int level = 1; level < 4; ++level) {
        HandleArray *arr = lists[level];
        if (!arr || !arr->data || !arr->count) continue;
        for (UInt32 i = 0; i < arr->count; ++i) {
            UInt32 handle = arr->data[i];
            if (!handle) continue;
            NiPointer<TESObjectREFR> ref;
            LookupREFRByHandle(handle, ref);
            auto *actor = static_cast<Actor *>(ref.get());
            if (ShouldCatchUp(actor, player)) handles.push_back(handle);
        }
    }
    if (handles.empty()) return;

    ULONGLONG start = GetTickCount64();
    UInt32 moved = 0;
    for (UInt32 handle : handles) {
        NiPointer<TESObjectREFR> ref;
        LookupREFRByHandle(handle, ref);
        auto *actor = static_cast<Actor *>(ref.get());
        if (!actor || !ShouldCatchUp(actor, player)) continue;
        MoveToPackageLocation(actor, 0, nullptr);
        ++moved;
    }
    _MESSAGE("wait catch-up: moved %u offscreen scheduled actors in %llu ms", moved, GetTickCount64() - start);
}

void TellThenFastTravel(Actor *player, TESObjectREFR *landing, void *request) {
    NoteFastTravel(landing);
    FastTravel(player, landing, request);
}

// FO3/FNV fast-travel hourly heal (issue #21; docs/reference/fallout_sleep_wait_travel.md): each whole traveled hour
// heals 2 seconds' worth at the player's Endurance-derived HealRate (5 at END 6..8, 10 at END 9..10) + HealRate AV.
void OnFastTravelTime(Actor *player, float travelSeconds) {
    UpdateGameTime(player, travelSeconds);
    if (!player || player != *g_player || travelSeconds <= 0.0f || !HasConvertedPlugin()) return;
    auto *cal = *g_calendar ? static_cast<UInt8 *>(*g_calendar) : nullptr;
    auto *ts = cal ? *reinterpret_cast<UInt8 **>(cal + 0x30) : nullptr;
    float timeScale = ts ? *reinterpret_cast<float *>(ts + 0x30) : 20.0f;
    int wholeHours = static_cast<int>(travelSeconds * timeScale / 3600.0f);
    if (wholeHours <= 0) return;
    auto *endAV = static_cast<ActorValueInfo *>(LookupFormByID(AV_ENDURANCE));
    auto *hrAV = static_cast<ActorValueInfo *>(LookupFormByID(AV_HEAL_RATE));
    float endurance = endAV ? player->actorValueOwner.GetValue(endAV) : 0.0f;
    float rate = (endurance >= 9.0f ? 10.0f : (endurance >= 6.0f ? 5.0f : 0.0f)) +
                 (hrAV ? std::max(0.0f, player->actorValueOwner.GetValue(hrAV)) : 0.0f);
    float heal = static_cast<float>(wholeHours) * (rate / 3600.0f) * 2.0f;
    if (heal <= 0.0f) return;
    void *avs = GetAVSingleton();
    auto *healthAV = avs ? *reinterpret_cast<ActorValueInfo **>(static_cast<UInt8 *>(avs) + AV_HEALTH_AT) : nullptr;
    if (!healthAV) return;
    using RestoreAVFn = void (*)(ActorValueOwner *, ActorValueInfo *, float);
    ActorValueOwner *owner = &player->actorValueOwner;
    (*reinterpret_cast<RestoreAVFn **>(owner))[RESTORE_AV_SLOT](owner, healthAV, heal);
}

bool AnyBlockingMenuOpen(UI *ui) {
    static const char *const MENUS[] = {
        "SitWaitMenu", "SleepWaitMenu", "DialogueMenu", "PipboyMenu", "LoadingMenu", "MainMenu",
        "Console", "BarterMenu", "ContainerMenu", "TerminalMenu", "LockpickingMenu", "WorkshopMenu",
    };
    for (const char *name : MENUS) {
        BSFixedString s(name);
        if (ui->IsMenuOpen(s)) return true;
    }
    return false;
}

}  // namespace

UInt32 MappedWaitKey() {
    InputManager *mgr = *g_inputMgr;
    if (mgr) {
        BSFixedString wait("Wait");
        for (UInt32 ctx = 0; ctx < InputManager::kContextCount; ++ctx) {
            if (!mgr->context[ctx]) continue;
            UInt32 key = mgr->GetMappedKey(wait, InputEvent::kDeviceType_Keyboard, ctx);
            if (key != 0xFF) return key;
        }
    }
    return DEFAULT_WAIT_VK;
}

namespace {

// The menu without a chair or a bed. 0x107CC60 runs CanSleepWait (0xD57AA0) for combat, enemies, swimming, air,
// trespass and the cell's Can't Wait, and a bed calls it (0x44CCF6) with its handle and true.
void ShowSleepWaitMenu(StaticFunctionTag *, bool sleep) {
    UInt32 handle = *g_invalidRefHandle;
    OpenSleepWaitMenu(&handle, sleep);
}

// Standing Wait without a chair (issue #21): inspects unconsumed keyboard ButtonEvents in Main::Update's unpaused
// BSInputEventQueue::Dispatch(queue, PlayerControls) call (0xC34EE7 -> 0x1673AE0).
void OnPlayerInputDispatch(void *queue, void *receiver) {
    bool openWait = false;
    if (queue && receiver && HasConvertedPlugin()) {
        UInt32 lastSeq = *reinterpret_cast<UInt32 *>(static_cast<UInt8 *>(receiver) + 8);
        if (lastSeq != 0xFFFFFFFF) {
            UInt32 waitKey = MappedWaitKey();
            auto *ev = *reinterpret_cast<UInt8 **>(static_cast<UInt8 *>(queue) + 0x1480);
            for (; ev; ev = *reinterpret_cast<UInt8 **>(ev + 0x18)) {
                if (*reinterpret_cast<UInt32 *>(ev + 0x20) < lastSeq) continue;
                UInt32 dev = *reinterpret_cast<UInt32 *>(ev + 0x08);
                UInt32 etype = *reinterpret_cast<UInt32 *>(ev + 0x10);
                if (dev != InputEvent::kDeviceType_Keyboard || etype != InputEvent::kEventType_Button) continue;
                UInt32 keyMask = *reinterpret_cast<UInt32 *>(ev + 0x30);
                float isDown = *reinterpret_cast<float *>(ev + 0x38);
                float timer = *reinterpret_cast<float *>(ev + 0x3C);
                if (isDown > 0.0f && timer == 0.0f &&
                    (keyMask == waitKey || (waitKey == DEFAULT_WAIT_VK && keyMask == 0x14))) {
                    UI *ui = *g_ui;
                    InputManager *mgr = *g_inputMgr;
                    Actor *player = *g_player;
                    UInt32 sitState =
                        player ? ((*reinterpret_cast<UInt32 *>(reinterpret_cast<UInt8 *>(player) + 0x130) >> 17) & 0xF)
                               : 1;
                    if (ui && !ui->numPauseGame && mgr && !mgr->allowTextInput && player && !IsDead(player) &&
                        sitState == 0 && !AnyBlockingMenuOpen(ui)) {
                        *reinterpret_cast<UInt32 *>(ev + 0x24) = 2;
                        openWait = true;
                        break;
                    }
                }
            }
        }
    }
    DispatchInputQueue(queue, receiver);
    if (openWait) ShowSleepWaitMenu(nullptr, false);
}

F4SETaskInterface *g_waitTasks = nullptr;

// The player's rest, on the game's thread. Papyrus's Game.PassTime passes 100 hours whatever it is given (0xC4FB46).
class PassHoursTask : public ITaskDelegate {
public:
    explicit PassHoursTask(SInt32 hours) : hours_(hours) {}

    void Run() override {
        Actor *player = *g_player;
        if (!player) return;
        PassGameHours(player, hours_, false);
        ResetHealthAndLimbs(player);
        _MESSAGE("the player rested %d hours", hours_);
    }

private:
    SInt32 hours_;
};

void PassHours(StaticFunctionTag *, UInt32 hours) {
    if (SInt32(hours) > 0 && g_waitTasks) g_waitTasks->AddTask(new PassHoursTask(SInt32(hours)));
}

}  // namespace

void ResetWaitPackages() {
    std::lock_guard<std::mutex> hold(g_pkgLock);
    g_lastScheduled.clear();
}

void RegisterWait(VirtualMachine *vm, void *tasks) {
    g_waitTasks = static_cast<F4SETaskInterface *>(tasks);
    vm->RegisterFunction(
        new NativeFunction1<StaticFunctionTag, void, UInt32>("PassHours", EXTENDER_SCRIPT, PassHours, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, void, bool>(
        "ShowSleepWaitMenu", EXTENDER_SCRIPT, ShowSleepWaitMenu, vm));
}

bool HookWaitTravel() {
    uintptr_t site = WAIT_EVAL_CALL.GetUIntPtr();
    bool found = CallsTarget(site, EvaluateWaitPackages.GetUIntPtr());
    bool hooked = found && g_branchTrampoline.Write5Call(site, uintptr_t(CatchUpOnWait));
    bool hMove = CallsTarget(MOVE_CLEAR_PKG_CALL.GetUIntPtr(), ClearActorPackage.GetUIntPtr()) &&
                 g_branchTrampoline.Write5Call(MOVE_CLEAR_PKG_CALL.GetUIntPtr(), uintptr_t(PreservePackageAfterMove));
    bool hDplt = CallsTarget(PICK_DPLT_CALL.GetUIntPtr(), PickDefaultPackageList.GetUIntPtr()) &&
                 g_branchTrampoline.Write5Call(PICK_DPLT_CALL.GetUIntPtr(), uintptr_t(PickFallbackOrKeep));
    bool hPick = CallsTarget(PICK_SET_PKG_CALL.GetUIntPtr(), SetCurrentPackage.GetUIntPtr()) &&
                 g_branchTrampoline.Write5Call(PICK_SET_PKG_CALL.GetUIntPtr(), uintptr_t(TrackPickedPackage));
    bool hFast = CallsTarget(FAST_TRAVEL_TIME_CALL.GetUIntPtr(), UpdateGameTime.GetUIntPtr()) &&
                 g_branchTrampoline.Write5Call(FAST_TRAVEL_TIME_CALL.GetUIntPtr(), uintptr_t(OnFastTravelTime));
    bool hTell = CallsTarget(FAST_TRAVEL_CALL.GetUIntPtr(), FastTravel.GetUIntPtr()) &&
                 g_branchTrampoline.Write5Call(FAST_TRAVEL_CALL.GetUIntPtr(), uintptr_t(TellThenFastTravel));
    bool hWait = CallsTarget(PLAYER_INPUT_DISPATCH_CALL.GetUIntPtr(), DispatchInputQueue.GetUIntPtr()) &&
                 g_branchTrampoline.Write5Call(PLAYER_INPUT_DISPATCH_CALL.GetUIntPtr(),
                                               uintptr_t(OnPlayerInputDispatch));
    _MESSAGE("wait offscreen schedule catch-up %s, package keep=%d/%d/%d, fast-travel heal=%d, event=%d, standing wait=%d",
             hooked ? "hooked" : found ? "not hooked" : "not hooked (call not found)", hMove, hDplt, hPick, hFast,
             hTell, hWait);
    return hooked && hMove && hDplt && hPick && hFast && hTell && hWait;
}

}  // namespace condition
