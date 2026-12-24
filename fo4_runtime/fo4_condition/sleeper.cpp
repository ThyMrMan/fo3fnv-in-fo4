// F3NV: redirect crosshair pick from an occupied converted bed to its sleeping occupant (issue #85, D93),
// and keep HUD activate prompts visible for unconscious converted NPCs (issue #232).
//
// Fallout4.exe 1.11.240. Converted FO3/FNV beds have Havok collision boxes that enclose a sleeping or comatose
// occupant's body, so CrosshairPickData's raycast hits the bed (FURN) instead of the sleeper (e.g. Reilly, Caesar,
// Uncle Roe, Red), showing "Sleep BED" and preventing the player from waking or talking to them.
//
// CrosshairPickData::DoPick calls CrosshairPickData::SetPickData (0x994570) at its sole call site 0x996DDB to
// commit the picked ObjectRefHandle (entry[0] -> +0x08, entry[1] -> +0x0C), compute canActivate/lifeState, and
// broadcast CrosshairChangeEvent (0x999910) to HUDMenu. Hooking 0x996DDB redirects both handles to the sleeping or
// unconscious occupant of a converted FURN bed before SetPickData runs, so HUD rollover, E activation, and all
// CrosshairPickData readers see the sleeper consistently.
//
// In FO4, Actor::SetUnconscious(true) (0xC74040) sets ActorState::lifeState = 3 (kUnconscious). HUDRollover's
// actor-state gate (0xA25390, called at 0xA2570C) allows kAlive (0), kRestrained (6), and kEssentialDown (7 with
// kCanSpeakToEssentialDown), but rejects kUnconscious (3), hiding the activate prompt on 35 converted scripts that
// pair SetUnconscious 1 with OnActivate (Reilly, Victor, Fisto, Injured Boomers, Calvert, Sally, Muggy).
// TESNPC::GetActivateText (0x656D60) already formats text for lifeState == 3, ActivateRef (0x5144B0) dispatches
// OnActivate, and TESNPC::Activate (0x655D60) still skips dialogue for lifeState == 3 so unscripted unconscious
// actors never open bogus dialogue.
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/GameObjects.h"
#include "f4se/GameReferences.h"
#include "f4se/GameRTTI.h"
#include "f4se_common/BranchTrampoline.h"

#include <cmath>

namespace condition {

namespace {

using SetPickFn = void (*)(void *pickData, UInt32 *entry, float *hitPos);
using RolloverAllowsFn = bool (*)(void *nodes);
using GetPickRefFn = UInt32 *(*)(void *pickData, UInt32 *outHandle);
using IsDeadFn = bool (*)(Actor *, bool);
using SitSleepFn = UInt32 (*)(const void *);

RelocAddr<SetPickFn> SetPickData(0x994570);
RelocAddr<uintptr_t> SET_PICK_CALL(0x996DDB);
RelocAddr<RolloverAllowsFn> RolloverAllows(0xA25390);
RelocAddr<uintptr_t> ROLLOVER_ALLOWS_CALL(0xA2570C);
RelocAddr<GetPickRefFn> GetPickRef(0x9942B0);
RelocPtr<void *> g_crosshairPickData(0x30F9FF8);
RelocPtr<UInt8 *> g_processLists(0x30E71C0);

const size_t HIGH_LIST_OFFSET = 0xA0;
const size_t ACTOR_STATE_SUB = 0x128, ACTOR_STATE_BITS = 0x130, ACTOR_PROCESS = 0x300;
const size_t PROC_MIDDLE_HIGH = 0x08, MH_CURRENT_FURN = 0x3A4, MH_OCCUPIED_FURN = 0x3A8;
const size_t IS_DEAD_SLOT = 0x600 / sizeof(void *), SIT_SLEEP_SLOT = 0x24;
const UInt32 FLAG_SKIP = 0x00000820;  // Disabled | Deleted.
const UInt32 SLEEP_MIN = 5, SLEEP_MAX = 8;  // kWantToSleep .. kWantToWake.
const UInt32 LIFE_UNCONSCIOUS = 3, LIFE_ESSENTIAL_DOWN = 7;  // ACTOR_LIFE_STATE (bits 17..20).
const UInt32 KW_IS_SLEEP_FURNITURE = 0x00021B18;
const float BED_XY_SQ = 65.0f * 65.0f, BED_Z_MAX = 50.0f;

struct HandleArray {
    UInt32 *data;
    UInt32 capacity;
    UInt32 pad;
    UInt32 count;
};

bool IsDead(Actor *actor) {
    return (*reinterpret_cast<IsDeadFn **>(actor))[IS_DEAD_SLOT](actor, false);
}

UInt32 SitSleepState(Actor *actor) {
    const void *state = reinterpret_cast<const UInt8 *>(actor) + ACTOR_STATE_SUB;
    return (*reinterpret_cast<SitSleepFn *const *>(state))[SIT_SLEEP_SLOT](state);
}

bool IsSleeping(Actor *actor) {
    UInt32 s = SitSleepState(actor);
    return s >= SLEEP_MIN && s <= SLEEP_MAX;
}

UInt32 LifeState(Actor *actor) {
    UInt32 bits = *reinterpret_cast<const UInt32 *>(reinterpret_cast<const UInt8 *>(actor) + ACTOR_STATE_BITS);
    return (bits >> 17) & 0xF;
}

bool IsUnconscious(Actor *actor) {
    UInt32 life = LifeState(actor);
    return life == LIFE_UNCONSCIOUS || life == LIFE_ESSENTIAL_DOWN;
}

bool IsSleepBed(TESForm *base) {
    if (!base || base->formType != kFormType_FURN) return false;
    auto *kwForm = DYNAMIC_CAST(base, TESForm, BGSKeywordForm);
    if (!kwForm) return false;
    for (UInt32 i = 0; kwForm->keywords && i < kwForm->numKeywords; ++i) {
        if (kwForm->keywords[i] && kwForm->keywords[i]->formID == KW_IS_SLEEP_FURNITURE) return true;
    }
    return false;
}

bool OccupiesFurniture(Actor *actor, UInt32 furnHandle) {
    auto *proc = *reinterpret_cast<UInt8 **>(reinterpret_cast<UInt8 *>(actor) + ACTOR_PROCESS);
    auto *midHigh = proc ? *reinterpret_cast<UInt8 **>(proc + PROC_MIDDLE_HIGH) : nullptr;
    if (!midHigh) return false;
    UInt32 cur = *reinterpret_cast<UInt32 *>(midHigh + MH_CURRENT_FURN);
    UInt32 occ = *reinterpret_cast<UInt32 *>(midHigh + MH_OCCUPIED_FURN);
    return cur == furnHandle || occ == furnHandle;
}

bool LyingOnBed(Actor *actor, TESObjectREFR *bed) {
    float dx = actor->pos.x - bed->pos.x;
    float dy = actor->pos.y - bed->pos.y;
    float dz = actor->pos.z - bed->pos.z;
    return (dx * dx + dy * dy <= BED_XY_SQ) && std::fabs(dz) <= BED_Z_MAX;
}

UInt32 FindSleeper(TESObjectREFR *bed, UInt32 bedHandle, bool isBed) {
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
        bool occupies = OccupiesFurniture(actor, bedHandle);
        bool sleeping = IsSleeping(actor);
        bool unconscious = IsUnconscious(actor);
        bool match = (occupies && (isBed || sleeping)) || (isBed && LyingOnBed(actor, bed) && (sleeping || unconscious));
        if (match) return handle;
    }
    return 0;
}

UInt32 RedirectBedHandle(UInt32 handle) {
    if (!handle) return 0;
    NiPointer<TESObjectREFR> ref;
    LookupREFRByHandle(handle, ref);
    if (!ref || !ref->baseForm || ref->baseForm->formType != kFormType_FURN) return 0;
    if (!ConvertedPlugin(ref.get()) && !ConvertedPlugin(ref->baseForm)) return 0;
    return FindSleeper(ref.get(), handle, IsSleepBed(ref->baseForm));
}

void SetPickWithSleeper(void *pickData, UInt32 *entry, float *hitPos) {
    if (entry) {
        UInt32 bedHandle = entry[0] ? entry[0] : entry[1];
        UInt32 sleeper = RedirectBedHandle(bedHandle);
        if (sleeper) {
            if (entry[0] == bedHandle) entry[0] = sleeper;
            if (entry[1] == bedHandle || entry[1] == 0) entry[1] = sleeper;
        }
    }
    SetPickData(pickData, entry, hitPos);
}

bool RolloverAllowsUnconscious(void *nodes) {
    if (RolloverAllows(nodes)) return true;
    void *pick = *g_crosshairPickData;
    if (!pick) return false;
    UInt32 handle = 0;
    GetPickRef(pick, &handle);
    if (!handle) return false;
    NiPointer<TESObjectREFR> ref;
    LookupREFRByHandle(handle, ref);
    auto *actor = ref && ref->formType == kFormType_ACHR ? static_cast<Actor *>(ref.get()) : nullptr;
    return actor && actor != *g_player && !(actor->flags & FLAG_SKIP) && !IsDead(actor) &&
           LifeState(actor) == LIFE_UNCONSCIOUS && ConvertedActor(actor);
}

}  // namespace

bool HookSleeperPick() {
    uintptr_t site = SET_PICK_CALL.GetUIntPtr();
    bool found = CallsTarget(site, SetPickData.GetUIntPtr());
    bool hooked = found && g_branchTrampoline.Write5Call(site, uintptr_t(SetPickWithSleeper));
    _MESSAGE("occupied bed sleeper pick %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (call not found)");
    uintptr_t rsite = ROLLOVER_ALLOWS_CALL.GetUIntPtr();
    bool rfound = CallsTarget(rsite, RolloverAllows.GetUIntPtr());
    bool rhooked = rfound && g_branchTrampoline.Write5Call(rsite, uintptr_t(RolloverAllowsUnconscious));
    _MESSAGE("unconscious actor rollover %s", rhooked ? "hooked" : rfound ? "not hooked" : "not hooked (call not found)");
    return hooked && rhooked;
}

}  // namespace condition
