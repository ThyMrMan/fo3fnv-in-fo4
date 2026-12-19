// F3NV: offscreen scheduled actor catch-up on Sleep/Wait exit (issue #45, D44).
//
// Fallout4.exe 1.11.240. During Wait (0xD5D4F0), low-process actors tick once per game hour, and SleepWaitExit
// (0xD54D60) calls ProcessLists package evaluation (0xDAA1A0 at 0xD54D81) and high-process update (0xDA8620 at
// 0xD54D8D) without calling Actor::MoveToPackageLocation (0xC729E0) for offscreen actors. FO3/FNV teleports offscreen
// actors to their scheduled Eat/Sleep/Travel package location when Wait ends. Hooking 0xD54D81 snapshots offscreen
// converted actors (middleHigh/middleLow/low lists, no loaded 3D, not in the player's cell, alive, enabled, not in
// combat, not a teammate) whose active package has a schedule (PACK_SCHED_DATA.duration > 0) and calls 0xC729E0(actor,
// 0, nullptr) after 0xDAA1A0 finishes and before 0xDA8620 runs.
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/GameReferences.h"
#include "f4se_common/BranchTrampoline.h"

#include <vector>
#include <windows.h>

namespace condition {

namespace {

using WaitEvalFn = void (*)(void *);
using MoveToPkgFn = void (*)(Actor *, UInt8, void *);
using ActorTestFn = bool (*)(void *, UInt32, Actor *);
using IsDeadFn = bool (*)(Actor *, bool);
using Get3DFn = void *(*)(TESObjectREFR *);

RelocAddr<WaitEvalFn> EvaluateWaitPackages(0xDAA1A0);
RelocAddr<MoveToPkgFn> MoveToPackageLocation(0xC729E0);
RelocAddr<ActorTestFn> IsActorInCombat(0x1107A60);
RelocAddr<uintptr_t> WAIT_EVAL_CALL(0xD54D81);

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
    return *reinterpret_cast<SInt32 *>(pkg + PACKAGE_DURATION) > 0;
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

}  // namespace

bool HookWaitTravel() {
    uintptr_t site = WAIT_EVAL_CALL.GetUIntPtr();
    bool found = CallsTarget(site, EvaluateWaitPackages.GetUIntPtr());
    bool hooked = found && g_branchTrampoline.Write5Call(site, uintptr_t(CatchUpOnWait));
    _MESSAGE("wait offscreen schedule catch-up %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (call not found)");
    return hooked;
}

}  // namespace condition
