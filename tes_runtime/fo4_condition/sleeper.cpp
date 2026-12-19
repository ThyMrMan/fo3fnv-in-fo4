// F3NV: redirect crosshair pick from an occupied converted bed to its sleeping occupant (issue #85, D93).
//
// Fallout4.exe 1.11.240. Converted FO3/FNV beds have Havok collision boxes that enclose a sleeping or comatose
// occupant's body, so CrosshairPickData's raycast hits the bed (FURN) instead of the sleeper (e.g. Reilly, Caesar,
// Uncle Roe, Red), showing "Sleep BED" and preventing the player from waking or talking to them.
//
// CrosshairPickData::GetTarget (0x9942B0, used by both the HUD prompt and PlayerCharacter::Activate at 0xD698BB)
// calls 0x9947D0 at 0x9942D4 to read the picked ObjectRefHandle. Hooking 0x9942D4 checks whether the picked ref is
// a converted FURN and, if any living high-process actor is currently sleeping in that furniture (occupiedFurniture
// or currentFurniture matches the bed handle and DoGetSitSleepState is 5..8), returns that actor's handle instead.
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/GameReferences.h"
#include "f4se_common/BranchTrampoline.h"

namespace condition {

namespace {

using PickPtrFn = UInt32 *(*)(void *);
using IsDeadFn = bool (*)(Actor *, bool);
using SitSleepFn = UInt32 (*)(const void *);

RelocAddr<PickPtrFn> GetPickHandlePtr(0x9947D0);
RelocAddr<uintptr_t> PICK_PTR_CALL(0x9942D4);
RelocPtr<UInt8 *> g_processLists(0x30E71C0);

const size_t HIGH_LIST_OFFSET = 0xA0;
const size_t ACTOR_STATE_SUB = 0x128, ACTOR_PROCESS = 0x300;
const size_t PROC_MIDDLE_HIGH = 0x08, MH_CURRENT_FURN = 0x3A4, MH_OCCUPIED_FURN = 0x3A8;
const size_t IS_DEAD_SLOT = 0x600 / sizeof(void *), SIT_SLEEP_SLOT = 0x24;
const UInt32 FLAG_SKIP = 0x00000820;  // Disabled | Deleted.
const UInt32 SLEEP_MIN = 5, SLEEP_MAX = 8;  // kWantToSleep .. kWantToWake.

struct HandleArray {
    UInt32 *data;
    UInt32 capacity;
    UInt32 pad;
    UInt32 count;
};

bool IsDead(Actor *actor) {
    return (*reinterpret_cast<IsDeadFn **>(actor))[IS_DEAD_SLOT](actor, false);
}

bool IsSleeping(Actor *actor) {
    const void *state = reinterpret_cast<const UInt8 *>(actor) + ACTOR_STATE_SUB;
    UInt32 s = (*reinterpret_cast<SitSleepFn *const *>(state))[SIT_SLEEP_SLOT](state);
    return s >= SLEEP_MIN && s <= SLEEP_MAX;
}

bool OccupiesFurniture(Actor *actor, UInt32 furnHandle) {
    auto *proc = *reinterpret_cast<UInt8 **>(reinterpret_cast<UInt8 *>(actor) + ACTOR_PROCESS);
    auto *midHigh = proc ? *reinterpret_cast<UInt8 **>(proc + PROC_MIDDLE_HIGH) : nullptr;
    if (!midHigh) return false;
    UInt32 cur = *reinterpret_cast<UInt32 *>(midHigh + MH_CURRENT_FURN);
    UInt32 occ = *reinterpret_cast<UInt32 *>(midHigh + MH_OCCUPIED_FURN);
    return cur == furnHandle || occ == furnHandle;
}

UInt32 FindSleeper(UInt32 bedHandle) {
    UInt8 *pl = *g_processLists;
    Actor *player = *g_player;
    if (!pl || !player) return 0;
    auto *high = *reinterpret_cast<HandleArray **>(pl + HIGH_LIST_OFFSET);
    if (!high || !high->data || !high->count) return 0;
    for (UInt32 i = 0; i < high->count; ++i) {
        UInt32 handle = high->data[i];
        if (!handle) continue;
        NiPointer<TESObjectREFR> ref;
        LookupREFRByHandle(handle, ref);
        auto *actor = ref && ref->formType == kFormType_ACHR ? static_cast<Actor *>(ref.get()) : nullptr;
        if (!actor || actor == player || (actor->flags & FLAG_SKIP) || IsDead(actor)) continue;
        if (OccupiesFurniture(actor, bedHandle) && IsSleeping(actor)) return handle;
    }
    return 0;
}

UInt32 *PickWithSleeper(void *pickData) {
    UInt32 *ptr = GetPickHandlePtr(pickData);
    UInt32 handle = ptr ? *ptr : 0;
    if (!handle) return ptr;
    NiPointer<TESObjectREFR> ref;
    LookupREFRByHandle(handle, ref);
    if (!ref || !ref->baseForm || ref->baseForm->formType != kFormType_FURN) return ptr;
    if (!ConvertedPlugin(ref.get()) && !ConvertedPlugin(ref->baseForm)) return ptr;
    UInt32 sleeper = FindSleeper(handle);
    if (!sleeper) return ptr;
    thread_local UInt32 redirected = 0;
    redirected = sleeper;
    return &redirected;
}

}  // namespace

bool HookSleeperPick() {
    uintptr_t site = PICK_PTR_CALL.GetUIntPtr();
    bool found = CallsTarget(site, GetPickHandlePtr.GetUIntPtr());
    bool hooked = found && g_branchTrampoline.Write5Call(site, uintptr_t(PickWithSleeper));
    _MESSAGE("occupied bed sleeper pick %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (call not found)");
    return hooked;
}

}  // namespace condition
